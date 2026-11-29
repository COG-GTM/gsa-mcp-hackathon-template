"""The API key's lifecycle: never exposed, rotated without a restart, and
spent against a rate limit that every user of the server shares."""

from __future__ import annotations

import logging

import pytest
from fastmcp import Client

from scorecard_mcp import quota as quota_module
from scorecard_mcp.api_key import REDACTED, RedactKeyFilter
from scorecard_mcp.app import mcp
from tests.conftest import TEST_KEY

SCHOOLS_URL = "https://api.data.gov/ed/collegescorecard/v1/schools?id=131496"

CALLS = [
    ("scorecard_search_schools", {"name": "Georgetown"}),
    ("scorecard_get_school", {"school_id": "131496"}),
    ("scorecard_fetch_url", {"url": SCHOOLS_URL}),
]


async def call(tool: str, arguments: dict) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments)
    return result.data


# ── The key never appears in a log line, an error message or a URL ───────────


@pytest.fixture
def raw_logs():
    """Every log record from every logger, with no redaction filter applied,
    so the test checks what the code writes and not what the filter hides."""
    records: list[str] = []
    handler = logging.Handler(level=logging.DEBUG)
    handler.emit = lambda record: records.append(record.getMessage())
    root = logging.getLogger()
    previous_level = root.level
    root.handlers.insert(0, handler)  # before any handler that redacts
    root.setLevel(logging.DEBUG)
    yield records
    root.removeHandler(handler)
    root.setLevel(previous_level)


@pytest.mark.parametrize(("tool", "arguments"), CALLS)
@pytest.mark.parametrize(
    "outcome",
    [
        "school_131496",
        "error_403_api_key_invalid",
        "error_429_over_rate_limit",
        "connection failure",
    ],
)
async def test_key_never_in_logs_errors_or_urls(
    scorecard_api, raw_logs, tool, arguments, outcome
):
    if outcome == "connection failure":
        scorecard_api.fail_next()
    else:
        scorecard_api.add(outcome)

    result = await call(tool, arguments)

    request = scorecard_api.requests[0]
    assert request.headers["x-api-key"] == TEST_KEY  # sent, but only as a header
    assert TEST_KEY not in str(request.url)
    assert raw_logs  # the calls were logged
    assert TEST_KEY not in "\n".join(raw_logs)
    assert TEST_KEY not in str(result)


def test_log_filter_redacts_a_key_that_a_library_logs():
    record = logging.LogRecord(
        "httpx", logging.DEBUG, __file__, 1, "headers: X-Api-Key=%s", (TEST_KEY,), None
    )

    RedactKeyFilter().filter(record)

    assert record.getMessage() == f"headers: X-Api-Key={REDACTED}"


async def test_missing_key_is_a_clear_error_not_a_demo_key(scorecard_api, monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "")

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert "no api.data.gov key configured" in result["error"]
    assert scorecard_api.requests == []


# ── Rotation without a restart ───────────────────────────────────────────────


@pytest.fixture
def key_file(tmp_path, monkeypatch):
    path = tmp_path / "data_gov_api_key"
    path.write_text("old-key\n")
    monkeypatch.setenv("DATA_GOV_API_KEY_FILE", str(path))
    return path


async def test_rotated_key_is_used_on_the_next_call(scorecard_api, key_file):
    scorecard_api.add("school_131496")
    scorecard_api.add("school_131496")

    await call("scorecard_get_school", {"school_id": "131496"})
    key_file.write_text("new-key\n")
    await call("scorecard_get_school", {"school_id": "131496"})

    sent = [r.headers["x-api-key"] for r in scorecard_api.requests]
    assert sent == ["old-key", "new-key"]


async def test_key_rotated_mid_request_is_retried_once(scorecard_api, key_file):
    """The old key is revoked while a request is in flight."""
    scorecard_api.add("error_403_api_key_invalid")
    scorecard_api.add("school_131496")
    served = scorecard_api.handler

    def rotate_after_first_request(request):
        response = served(request)
        key_file.write_text("new-key\n")
        return response

    scorecard_api.handler = rotate_after_first_request

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert result["name"] == "Georgetown University"
    sent = [r.headers["x-api-key"] for r in scorecard_api.requests]
    assert sent == ["old-key", "new-key"]


async def test_rejected_key_that_was_not_rotated_is_not_retried(scorecard_api):
    scorecard_api.add("error_403_api_key_invalid")

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert "API_KEY_INVALID" in result["error"]
    assert "retrying will not help" in result["error"]
    assert len(scorecard_api.requests) == 1


# ── The shared hourly rate limit ─────────────────────────────────────────────


async def test_rate_limited_error_tells_the_model_to_stop(scorecard_api):
    scorecard_api.add("error_429_over_rate_limit")

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert "shared by every user of this server" in result["error"]
    assert "Do not retry now" in result["error"]


async def test_no_upstream_calls_while_rate_limited(scorecard_api, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(quota_module.time, "monotonic", lambda: clock[0])
    scorecard_api.add("error_429_over_rate_limit", headers={"retry-after": "3600"})
    scorecard_api.add("school_131496")

    await call("scorecard_get_school", {"school_id": "131496"})
    blocked = await call("scorecard_get_school", {"school_id": "131496"})

    assert "try again in about 60 minutes" in blocked["error"]
    assert len(scorecard_api.requests) == 1  # the second call never left the server

    clock[0] += 3601
    after = await call("scorecard_get_school", {"school_id": "131496"})

    assert after["name"] == "Georgetown University"
    assert len(scorecard_api.requests) == 2


async def test_rotated_key_is_not_held_back_by_the_old_keys_block(
    scorecard_api, key_file
):
    scorecard_api.add("error_429_over_rate_limit")
    scorecard_api.add("school_131496")

    await call("scorecard_get_school", {"school_id": "131496"})
    key_file.write_text("new-key\n")
    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert result["name"] == "Georgetown University"


async def test_unreadable_key_file_is_a_clear_error(scorecard_api, key_file):
    key_file.write_bytes(b"\xff\xfe\x00")

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert "could not read its API key file" in result["error"]


async def test_result_warns_when_shared_quota_is_nearly_gone(scorecard_api):
    scorecard_api.add(
        "school_131496",
        headers={"x-ratelimit-limit": "1000", "x-ratelimit-remaining": "40"},
    )

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert result["quota_warning"].startswith("40 of 1000 api.data.gov requests")


async def test_no_warning_while_quota_is_healthy(scorecard_api):
    scorecard_api.add(
        "school_131496",
        headers={"x-ratelimit-limit": "1000", "x-ratelimit-remaining": "998"},
    )

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert "quota_warning" not in result

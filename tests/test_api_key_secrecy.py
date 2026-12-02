"""The api.data.gov key goes upstream in a header and nowhere else."""

from __future__ import annotations

import json
import logging

import pytest
from fastmcp import Client

from scorecard_mcp.app import mcp
from scorecard_mcp.config import settings

SECRET = "s3cr3tKeyValue0123456789abcdefghijklmnop"
SCHOOLS_URL = "https://api.data.gov/ed/collegescorecard/v1/schools"

CALLS = [
    ("scorecard_search_schools", {"name": "Georgetown"}),
    ("scorecard_get_school", {"school_id": "131496"}),
    ("scorecard_fetch_url", {"url": f"{SCHOOLS_URL}?id=131496&fields=id"}),
]
OUTCOMES = ["school_131496", "error_403_api_key_invalid", "connect_error"]


@pytest.fixture(autouse=True)
def secret_key(monkeypatch, caplog):
    monkeypatch.setattr(settings, "data_gov_api_key", SECRET)
    caplog.set_level(logging.DEBUG)


async def call(tool: str, arguments: dict) -> str:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    return json.dumps([result.data, [str(block) for block in result.content]])


@pytest.mark.parametrize("outcome", OUTCOMES)
@pytest.mark.parametrize(("tool", "arguments"), CALLS)
async def test_key_is_sent_in_header_only(
    scorecard_api, caplog, tool, arguments, outcome
):
    if outcome == "connect_error":
        scorecard_api.add_connect_error()
    else:
        scorecard_api.add(outcome)

    output = await call(tool, arguments)

    assert SECRET not in caplog.text
    assert SECRET not in output
    if outcome == "school_131496":
        assert "error" not in output
    else:
        assert "error" in output
        assert "api.data.gov" not in output
    (request,) = scorecard_api.requests
    assert SECRET not in str(request.url)
    assert "api_key" not in request.url.params
    assert request.headers["X-Api-Key"] == SECRET


async def test_fetch_url_does_not_send_key_to_other_hosts(scorecard_api, caplog):
    output = await call(
        "scorecard_fetch_url", {"url": "https://example.com/ed/collegescorecard/v1/"}
    )

    assert scorecard_api.requests == []
    assert "error" in output
    assert SECRET not in output
    assert SECRET not in caplog.text


async def test_fetch_url_drops_key_from_caller_url(scorecard_api, caplog):
    scorecard_api.add("school_131496")

    output = await call(
        "scorecard_fetch_url",
        {
            "url": f"{SCHOOLS_URL}?id=131496&id=110635&fields=id"
            f"&api_key={SECRET}&API_KEY={SECRET}"
        },
    )

    (request,) = scorecard_api.requests
    assert request.url.params.get_list("id") == ["131496", "110635"]
    assert request.url.params["fields"] == "id"
    assert "api_key" not in str(request.url).lower()
    assert "Georgetown University" in output
    assert SECRET not in output
    assert SECRET not in caplog.text


async def test_key_with_trailing_newline_is_stripped(
    scorecard_api, caplog, monkeypatch
):
    monkeypatch.setattr(settings, "data_gov_api_key", f"{SECRET}\n")
    scorecard_api.add("school_131496")

    await call("scorecard_get_school", {"school_id": "131496"})

    (request,) = scorecard_api.requests
    assert request.headers["X-Api-Key"] == SECRET
    assert SECRET not in caplog.text

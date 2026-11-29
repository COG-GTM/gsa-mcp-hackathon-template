"""Least-privilege scopes per tool, and an allowlisted audit record per call."""

from __future__ import annotations

import json
import logging

import pytest

from case_status_server.app import mcp
from case_status_server.audit import AUDIT_FIELDS, arguments_hash
from case_status_server.auth import TOOL_SCOPES

NOTE = "Applicant Jordan Rivera called about a late payment."


@pytest.fixture
def audit(caplog) -> list[dict]:
    """Audit records written during the test, parsed."""
    caplog.set_level(logging.INFO, logger="case_status.audit")

    class Records(list):
        def refresh(self) -> list[dict]:
            self[:] = [
                json.loads(r.getMessage())
                for r in caplog.records
                if r.name == "case_status.audit"
            ]
            return self

    return Records()


async def test_each_tool_asks_for_exactly_one_scope():
    assert TOOL_SCOPES == {
        "case_search": "cases:read",
        "case_get_status": "cases:read",
        "case_add_note": "cases:write",
    }
    tools = await mcp.local_provider.list_tools()
    assert {tool.name for tool in tools} == set(TOOL_SCOPES)
    assert all(tool.auth is not None for tool in tools)


async def test_read_only_token_cannot_write(sign_in, audit):
    _, call = sign_in("status-agent", scope="cases:read")

    assert (await call("case_search"))["total"] == 4
    refused = await call("case_add_note", {"case_id": "CS-2026-000163", "text": NOTE})

    assert "error" in refused
    assert [r["outcome"] for r in audit.refresh()] == ["ok", "denied"]


async def test_write_only_token_cannot_read(sign_in):
    _, call = sign_in("staff-casey", scope="cases:write")
    assert "error" in await call("case_get_status", {"case_id": "CS-2026-000123"})


async def test_audit_record_has_exactly_the_allowlisted_fields(sign_in, audit):
    _, call = sign_in("staff-casey")
    arguments = {"case_id": "CS-2026-000123", "text": NOTE}
    await call("case_add_note", arguments)

    (record,) = audit.refresh()
    assert tuple(record) == AUDIT_FIELDS
    assert record["time"].endswith("+00:00")
    assert record["user"] == "staff-casey"
    assert record["agent"] == "demo-mcp-client"
    assert record["tool"] == "case_add_note"
    assert record["arguments_sha256"] == arguments_hash(arguments)
    assert record["target"] == "CS-2026-000123"
    assert record["outcome"] == "ok"


async def test_logs_hold_no_case_content_and_no_tokens(sign_in, caplog):
    caplog.set_level(logging.INFO)
    token, call = sign_in("staff-casey")
    await call("case_add_note", {"case_id": "CS-2026-000123", "text": NOTE})
    await call("case_get_status", {"case_id": "CS-2026-000123"})

    everything = "\n".join(record.getMessage() for record in caplog.records)
    assert "case_status.audit" in {record.name for record in caplog.records}
    for secret in (NOTE, "Jordan Rivera", "late payment", token):
        assert secret not in everything


async def test_failed_lookup_is_recorded_as_an_error(sign_in, audit):
    _, call = sign_in("public-sam")
    await call("case_get_status", {"case_id": "CS-2026-000123"})
    assert audit.refresh()[-1]["outcome"] == "error"
    assert audit[-1]["user"] == "public-sam"


async def test_rejected_input_is_an_error_and_is_not_copied_into_the_log(
    sign_in, audit, caplog
):
    _, call = sign_in("staff-casey")
    await call("case_get_status", {"case_id": "123-45-6789"})

    (record,) = audit.refresh()
    assert record["outcome"] == "error"
    assert record["target"] == "invalid"
    assert "123-45-6789" not in caplog.text


async def test_unknown_tool_name_is_not_copied_into_the_log(sign_in, audit, caplog):
    _, call = sign_in("staff-casey")
    await call("text a caller typed", {})

    (record,) = audit.refresh()
    assert (record["tool"], record["outcome"]) == ("unknown", "error")
    assert "text a caller typed" not in caplog.text

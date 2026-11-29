"""Functional tests for the three tools against the mock case status API."""

from __future__ import annotations

from fastmcp import Client

from case_status_server.app import mcp
from mocks.case_api import app as case_api


async def call(name: str, arguments: dict) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool(name, arguments)
    return result.structured_content


async def test_case_search_filters_and_paginates():
    page = await call(
        "case_search", {"program": "benefits", "pagination": {"limit": 2}}
    )
    assert page["total"] == 5
    assert page["count"] == 2
    assert page["has_more"] is True
    assert page["next_offset"] == 2
    assert {item["program"] for item in page["items"]} == {"benefits"}


async def test_case_search_by_status():
    page = await call("case_search", {"status": "awaiting_documents"})
    assert page["total"] == 3
    assert all(item["status"] == "awaiting_documents" for item in page["items"])


async def test_case_get_status_returns_status_fields():
    case = await call("case_get_status", {"case_id": "CS-2026-000123"})
    assert case["status"] == "received"
    assert case["assigned_office"] == "Regional Benefits Office 4"
    assert "next_step" in case


async def test_case_get_status_unknown_case_gives_a_hint():
    result = await call("case_get_status", {"case_id": "CS-2026-999999"})
    assert "error" in result and "hint" in result


async def test_case_add_note_writes_to_the_case_file():
    note = await call(
        "case_add_note", {"case_id": "CS-2026-000123", "text": "Called applicant."}
    )
    assert note["note_id"] == "N-001"
    status = await call("case_get_status", {"case_id": "CS-2026-000123"})
    assert status["note_count"] == 1


async def test_upstream_calls_use_the_service_key():
    await call("case_get_status", {"case_id": "CS-2026-000123"})
    assert case_api.ACCESS_LOG[-1]["subject"] == "shared-service-key"

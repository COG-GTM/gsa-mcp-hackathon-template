"""Functional tests for the three tools against the mock case status API."""

from __future__ import annotations

import pytest


@pytest.fixture
def call(sign_in):
    """Call tools as a staff member approved for benefits and grants."""
    _, call = sign_in("staff-casey")
    return call


async def test_case_search_filters_and_paginates(call):
    page = await call(
        "case_search", {"program": "benefits", "pagination": {"limit": 2}}
    )
    assert page["total"] == 5
    assert page["count"] == 2
    assert page["has_more"] is True
    assert page["next_offset"] == 2
    assert {item["program"] for item in page["items"]} == {"benefits"}


async def test_case_search_by_status(call):
    page = await call("case_search", {"status": "awaiting_documents"})
    assert page["total"] == 2
    assert all(item["status"] == "awaiting_documents" for item in page["items"])


async def test_case_get_status_returns_status_fields(call):
    case = await call("case_get_status", {"case_id": "CS-2026-000123"})
    assert case["status"] == "received"
    assert case["assigned_office"] == "Regional Benefits Office 4"
    assert "next_step" in case


async def test_case_get_status_unknown_case_gives_a_hint(call):
    result = await call("case_get_status", {"case_id": "CS-2026-999999"})
    assert "error" in result and "hint" in result


async def test_case_add_note_writes_to_the_case_file(call):
    note = await call(
        "case_add_note", {"case_id": "CS-2026-000123", "text": "Called applicant."}
    )
    assert note["note_id"] == "N-001"
    status = await call("case_get_status", {"case_id": "CS-2026-000123"})
    assert status["note_count"] == 1

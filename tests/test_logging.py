"""Logs hold only allowlisted fields: no search text, URL or query string."""

from __future__ import annotations

import json
import logging

from fastmcp import Client

from scorecard_mcp.app import mcp
from scorecard_mcp.logging_utils import ALLOWED_LOG_FIELDS, log_event


async def test_search_text_and_query_string_are_never_logged(scorecard_api, caplog):
    caplog.set_level(logging.DEBUG)
    scorecard_api.add("search_georgetown")

    async with Client(mcp) as client:
        await client.call_tool(
            "scorecard_search_schools", {"name": "Georgetown", "state": "DC"}
        )

    assert "tool_call" in caplog.text  # the call was logged
    assert "Georgetown" not in caplog.text  # what the person searched for
    assert "school.name" not in caplog.text  # the query string
    assert "api.data.gov" not in caplog.text  # the URL
    assert "api_key" not in caplog.text


async def test_every_log_line_is_json_with_allowlisted_fields(scorecard_api, caplog):
    caplog.set_level(logging.INFO, logger="scorecard_mcp")
    scorecard_api.add("school_131496")

    async with Client(mcp) as client:
        await client.call_tool("scorecard_get_school", {"school_id": 131496})

    lines = [r.getMessage() for r in caplog.records if r.name == "scorecard_mcp"]
    assert lines
    for line in lines:
        fields = set(json.loads(line)) - {"event"}
        assert fields <= ALLOWED_LOG_FIELDS


def test_field_not_on_the_allowlist_is_dropped(caplog):
    caplog.set_level(logging.INFO, logger="scorecard_mcp")

    log_event("tool_call", tool="example", query="patient 123-45-6789")

    line = json.loads(caplog.records[-1].getMessage())
    assert line == {
        "event": "tool_call",
        "tool": "example",
        "dropped_fields": ["query"],
    }
    assert "123-45-6789" not in caplog.text

"""Smoke tests for the College Scorecard MCP server.

These verify the server imports and every submodule registers without error.
Tool behavior is covered in test_tools.py.
"""

from __future__ import annotations

import pytest
from fastmcp import FastMCP

from scorecard_mcp.app import mcp
from scorecard_mcp.config import settings


def test_server_is_importable():
    assert mcp is not None


def test_server_has_name():
    assert mcp.name == "College Scorecard MCP Server"


def test_default_transport_is_stdio():
    """Guard against accidentally shipping with a non-stdio default."""
    assert settings.mcp_transport == "stdio"


def test_tools_register_without_error():
    from scorecard_mcp.tools import register_tools

    register_tools(FastMCP("test"))  # must not raise


def test_prompts_register_without_error():
    from scorecard_mcp.prompts import register_prompts

    register_prompts(FastMCP("test"))  # must not raise


def test_resources_register_without_error():
    from scorecard_mcp.resources import register_resources

    register_resources(FastMCP("test"))  # must not raise


def test_routes_register_without_error():
    from scorecard_mcp.routes import register_routes

    register_routes(FastMCP("test"))  # must not raise


@pytest.mark.asyncio
async def test_tools_are_discoverable():
    tools = await mcp.list_tools()
    assert {t.name for t in tools} == {
        "scorecard_search_schools",
        "scorecard_get_school",
        "scorecard_get_school_fields",
    }

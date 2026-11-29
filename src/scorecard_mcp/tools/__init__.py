"""Tools submodule: one tool per file.

Each tool module exposes a `register(mcp)` function. This file aggregates them
into a single `register_tools(mcp)` that `app.py` calls.
"""

from __future__ import annotations

from scorecard_mcp.tools import get_school, get_school_fields, search_schools


def register_tools(mcp) -> None:
    """Register all tools with the MCP server."""
    search_schools.register(mcp)
    get_school.register(mcp)
    get_school_fields.register(mcp)


__all__ = ["register_tools"]

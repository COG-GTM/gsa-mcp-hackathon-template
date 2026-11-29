"""Tools submodule: one tool per file.

Each tool module exposes a `register(mcp)` function that attaches its
`@mcp.tool`-decorated function to the server. This file aggregates them into a
single `register_tools(mcp)` that `app.py` calls.
"""

from __future__ import annotations

from case_status_server.tools import case_add_note, case_get_status, case_search


def register_tools(mcp) -> None:
    """Register all tools with the MCP server."""
    case_search.register(mcp)
    case_get_status.register(mcp)
    case_add_note.register(mcp)


__all__ = ["register_tools"]

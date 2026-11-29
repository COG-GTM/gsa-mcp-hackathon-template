"""Tools submodule, one tool per file.

Each tool module exposes a `register(mcp)` function. This file aggregates them
into a single `register_tools(mcp)` that `app.py` calls.
"""

from __future__ import annotations

from datagov_catalog_mcp.tools import (
    get_dataset,
    list_organizations,
    search_datasets,
)


def register_tools(mcp) -> None:
    """Register all tools with the MCP server."""
    search_datasets.register(mcp)
    get_dataset.register(mcp)
    list_organizations.register(mcp)


__all__ = ["register_tools"]

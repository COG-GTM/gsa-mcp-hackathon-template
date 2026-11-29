"""Resources submodule: static/semi-static data the client can read directly.

Resources are addressable by URI and don't require a tool call. Good for data
dictionaries, reference tables (FIPS codes, agency acronyms), and schemas.

Each resource module exposes a `register(mcp)` function; this file aggregates
them into `register_resources(mcp)`.
"""

from __future__ import annotations

from case_status_server.resources import reference


def register_resources(mcp) -> None:
    """Register all resources with the MCP server."""
    reference.register(mcp)


__all__ = ["register_resources"]

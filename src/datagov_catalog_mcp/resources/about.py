"""Static information about this server."""

from __future__ import annotations

from fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    @mcp.resource("datagov://about")
    def about() -> str:
        """What this server is and where its data comes from."""
        return (
            "Data.gov Catalog MCP server\n\n"
            "Searches the Data.gov catalog of open government datasets using "
            "the public API at https://catalog.data.gov/api/v1/. No API key "
            "is needed."
        )

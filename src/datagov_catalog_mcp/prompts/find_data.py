"""Prompt that starts a dataset search conversation."""

from __future__ import annotations

from fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    @mcp.prompt()
    def find_data(topic: str) -> str:
        """Find open government datasets about a topic."""
        return (
            f"Find Data.gov datasets about {topic}. Search the catalog, then "
            "describe the three most relevant datasets and who publishes them."
        )

"""Prompt: compare two schools."""

from __future__ import annotations

from fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    @mcp.prompt()
    def compare_schools(first_school: str, second_school: str) -> str:
        """Compare two schools on cost, completion and earnings."""
        return (
            f"Compare {first_school} and {second_school} using College "
            "Scorecard data. Search for each school, get its details, then "
            "show admission rate, tuition, completion rate and median earnings "
            "side by side. Say which Scorecard release the numbers come from."
        )

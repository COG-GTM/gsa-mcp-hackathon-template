"""Prompt for writing a plain-language status update."""

from __future__ import annotations

from fastmcp import FastMCP


def register(mcp: FastMCP) -> None:
    """Register the case update prompt with the MCP server."""

    @mcp.prompt()
    def explain_case_status(case_id: str) -> str:
        """Explain where a case stands and what happens next.

        Args:
            case_id: Case number, e.g. CS-2026-000123.
        """
        return (
            f"Look up case {case_id} with the case_get_status tool. In two or "
            "three plain sentences, say what the current status means and what "
            "the next step is. Read case://reference/statuses if you need the "
            "meaning of a status. If the case cannot be found, say so and do "
            "not guess."
        )

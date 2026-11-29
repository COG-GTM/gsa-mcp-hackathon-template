"""Reference data the client can read without a tool call."""

from __future__ import annotations

import json

from fastmcp import FastMCP

STATUSES = {
    "received": "The application arrived and is waiting for intake review.",
    "in_review": "An adjudicator is reviewing the case.",
    "awaiting_documents": "The office asked the applicant for more documents.",
    "decided": "A decision has been made and the letter has been sent.",
    "closed": "The case is closed. No further action is expected.",
}

PROGRAMS = {
    "benefits": "Regional Benefits Office",
    "grants": "Office of Grants Management",
    "permits": "Field Permits Unit",
}


def register(mcp: FastMCP) -> None:
    """Register the reference resources with the MCP server."""

    @mcp.resource("case://reference/statuses", mime_type="application/json")
    def statuses() -> str:
        """What each case status means."""
        return json.dumps(STATUSES, indent=2)

    @mcp.resource("case://reference/programs", mime_type="application/json")
    def programs() -> str:
        """Program codes and the office that owns each."""
        return json.dumps(PROGRAMS, indent=2)

"""case_get_status: where one case stands and what happens next."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from fastmcp.server.auth import require_scopes

from case_status_server.auth import TOOL_SCOPES
from case_status_server.models import CaseId
from case_status_server.utils import UpstreamServiceError, fetch_json

STATUS_FIELDS = (
    "case_id",
    "program",
    "case_type",
    "status",
    "next_step",
    "assigned_office",
    "opened_date",
    "last_updated",
)


def register(mcp: FastMCP) -> None:
    """Register the case_get_status tool with the MCP server."""

    @mcp.tool(
        name="case_get_status",
        auth=require_scopes(TOOL_SCOPES["case_get_status"]),
        annotations={
            "title": "Get case status",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def case_get_status(case_id: CaseId) -> dict[str, Any]:
        """Get the current status of one case.

        Returns case_id, program, case_type, status, next_step,
        assigned_office, opened_date, last_updated (UTC), the applicant's name
        and the number of notes on the file. The case system updates in real
        time.
        """
        try:
            case = await fetch_json(f"cases/{case_id}")
        except UpstreamServiceError as exc:
            if exc.status_code == 404:
                return {
                    "error": f"No case {case_id} was found.",
                    "hint": "Check the case number, or use case_search to list cases.",
                }
            return {
                "error": str(exc),
                "hint": "The case system did not answer. Try again in a minute.",
            }
        result = {field: case[field] for field in STATUS_FIELDS}
        result["applicant_name"] = case["applicant"]["name"]
        result["note_count"] = len(case["notes"])
        return result

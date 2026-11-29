"""case_add_note: add a note to a case file."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from fastmcp.server.auth import require_scopes
from pydantic import Field

from case_status_server.auth import TOOL_SCOPES
from case_status_server.models import CaseId
from case_status_server.utils import UpstreamServiceError, fetch_json


def register(mcp: FastMCP) -> None:
    """Register the case_add_note tool with the MCP server."""

    @mcp.tool(
        name="case_add_note",
        auth=require_scopes(TOOL_SCOPES["case_add_note"]),
        annotations={
            "title": "Add a note to a case",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
    )
    async def case_add_note(
        case_id: CaseId,
        text: Annotated[
            str,
            Field(min_length=1, max_length=2000, description="The note to add."),
        ],
    ) -> dict[str, Any]:
        """Add a note to a case file. This writes to the case system.

        Calling it twice adds two notes. Returns the new note's note_id,
        author and created time (UTC).
        """
        try:
            note = await fetch_json(
                f"cases/{case_id}/notes", method="POST", json_body={"text": text}
            )
        except UpstreamServiceError as exc:
            if exc.status_code == 404:
                return {
                    "error": f"No case {case_id} was found.",
                    "hint": "Check the case number, or use case_search to list cases.",
                }
            return {
                "error": str(exc),
                "hint": "The note was not saved. Try again in a minute.",
            }
        return {k: note[k] for k in ("note_id", "author", "created")} | {
            "case_id": case_id
        }

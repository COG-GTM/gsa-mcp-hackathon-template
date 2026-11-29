"""case_search: list cases, optionally filtered by status and program."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from fastmcp.server.auth import require_scopes

from case_status_server.auth import TOOL_SCOPES
from case_status_server.models import CaseStatus, PaginationParams, Program
from case_status_server.utils import UpstreamServiceError, fetch_json


def register(mcp: FastMCP) -> None:
    """Register the case_search tool with the MCP server."""

    @mcp.tool(
        name="case_search",
        auth=require_scopes(TOOL_SCOPES["case_search"]),
        annotations={
            "title": "Search cases",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    )
    async def case_search(
        status: Annotated[
            CaseStatus | None, "Only return cases with this status."
        ] = None,
        program: Annotated[
            Program | None, "Only return cases owned by this program office."
        ] = None,
        pagination: PaginationParams | None = None,
    ) -> dict[str, Any]:
        """List cases in the agency case status system.

        Returns one summary per case: case_id, program, case_type, status and
        last_updated (UTC). The case system updates in real time. Use
        case_get_status for the next step and assigned office of one case.

        Returns:
            {"total", "count", "offset", "items", "has_more", "next_offset"}
        """
        pagination = pagination or PaginationParams()
        params: dict[str, Any] = {
            "limit": pagination.limit,
            "offset": pagination.offset,
        }
        if status:
            params["status"] = status.value
        if program:
            params["program"] = program.value
        try:
            payload = await fetch_json("cases", params=params)
        except UpstreamServiceError as exc:
            return {
                "error": str(exc),
                "hint": "The case system did not answer. Try again in a minute.",
            }
        items = payload["results"]
        next_offset = pagination.offset + len(items)
        has_more = next_offset < payload["total"]
        return {
            "total": payload["total"],
            "count": len(items),
            "offset": pagination.offset,
            "items": items,
            "has_more": has_more,
            "next_offset": next_offset if has_more else None,
        }

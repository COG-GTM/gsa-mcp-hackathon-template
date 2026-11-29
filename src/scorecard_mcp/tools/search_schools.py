"""Search College Scorecard schools by name and state."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from scorecard_mcp.logging_utils import log_event
from scorecard_mcp.models import (
    SEARCH_FIELDS,
    Page,
    PerPage,
    SchoolName,
    StateCode,
    shape_school,
)
from scorecard_mcp.utils import UpstreamServiceError, fetch_json


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="scorecard_search_schools",
        annotations={
            "title": "Search schools",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def scorecard_search_schools(
        name: SchoolName,
        state: StateCode | None = None,
        page: Page = 0,
        per_page: PerPage = 20,
    ) -> dict[str, Any]:
        """Search U.S. colleges in the Department of Education's College Scorecard.

        Returns each school's Scorecard id, name, city, state, website and
        undergraduate enrollment. Use the id with scorecard_get_school.
        Scorecard data is updated about once a year.
        """
        params: dict[str, Any] = {
            "school.name": name,
            "fields": ",".join(SEARCH_FIELDS),
            "page": page,
            "per_page": per_page,
        }
        if state:
            params["school.state"] = state

        try:
            payload = await fetch_json("schools", params=params)
        except UpstreamServiceError as exc:
            return {"error": str(exc)}

        meta = payload["metadata"]
        schools = [shape_school(r, SEARCH_FIELDS) for r in payload["results"]]
        # The search text is what a person asked. It is not logged.
        log_event(
            "tool_call",
            tool="scorecard_search_schools",
            state=state,
            page=page,
            per_page=per_page,
            result_count=len(schools),
        )
        return {
            "total": meta["total"],
            "page": meta["page"],
            "per_page": meta["per_page"],
            "has_more": (meta["page"] + 1) * meta["per_page"] < meta["total"],
            "schools": schools,
        }

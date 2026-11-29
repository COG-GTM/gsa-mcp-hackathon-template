"""Get one school's details from College Scorecard."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from scorecard_mcp.logging_utils import log_event
from scorecard_mcp.models import DETAIL_FIELDS, SchoolId, shape_school
from scorecard_mcp.utils import UpstreamServiceError, fetch_json


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="scorecard_get_school",
        annotations={
            "title": "Get school details",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def scorecard_get_school(
        school_id: SchoolId,
    ) -> dict[str, Any]:
        """Get admission rate, tuition, completion rate and median earnings
        for one school.

        Values come from the latest College Scorecard release. Rates are
        fractions between 0 and 1. Dollar amounts are U.S. dollars.
        """
        log_event("tool_call", tool="scorecard_get_school", school_id=school_id)
        try:
            payload = await fetch_json(
                "schools",
                params={"id": school_id, "fields": ",".join(DETAIL_FIELDS)},
            )
        except UpstreamServiceError as exc:
            return {"error": str(exc)}

        if not payload["results"]:
            return {"error": f"No school found with id {school_id}."}
        return shape_school(payload["results"][0], DETAIL_FIELDS)

"""Fetch any College Scorecard API URL.

The other tools cover a handful of fields. Scorecard has about 3,000, so this
tool lets the model write its own query URL for anything else.
"""

from __future__ import annotations

from typing import Annotated, Any

import httpx
from fastmcp import FastMCP

from scorecard_mcp.config import settings
from scorecard_mcp.logging_utils import log_event


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="scorecard_fetch_url",
        annotations={
            "title": "Fetch a Scorecard API URL",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def scorecard_fetch_url(
        url: Annotated[
            str,
            "A College Scorecard API URL, e.g. "
            "https://api.data.gov/ed/collegescorecard/v1/schools?id=131496"
            "&fields=latest.cost.avg_net_price.overall",
        ],
    ) -> dict[str, Any]:
        """Fetch a College Scorecard API URL and return the JSON response.

        Use this for fields the other tools do not return. The API key is
        added for you. Field names are listed in the data dictionary at
        https://collegescorecard.ed.gov/data/documentation/.
        """
        log_event("tool_call", tool="scorecard_fetch_url")
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
            try:
                response = await client.get(
                    url, params={"api_key": settings.data_gov_api_key}
                )
                response.raise_for_status()
                return response.json()
            except Exception as exc:
                log_event(
                    "tool_error",
                    tool="scorecard_fetch_url",
                    error_type=type(exc).__name__,
                )
                return {"error": "Request failed."}

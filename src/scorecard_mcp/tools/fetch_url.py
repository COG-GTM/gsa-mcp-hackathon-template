"""Fetch any College Scorecard API URL.

The other tools cover a handful of fields. Scorecard has about 3,000, so this
tool lets the model write its own query URL for anything else.
"""

from __future__ import annotations

from typing import Annotated, Any

import httpx
from fastmcp import FastMCP

from scorecard_mcp.api_key import ApiKeyError, current_api_key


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
        try:
            key = current_api_key()
        except ApiKeyError as exc:
            return {"error": str(exc)}
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
            try:
                response = await client.get(url, headers={"X-Api-Key": key})
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as exc:
                return {
                    "error": f"Request failed with status {exc.response.status_code}."
                }
            except Exception:
                return {"error": "Request failed."}

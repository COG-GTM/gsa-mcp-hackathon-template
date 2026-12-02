"""Fetch any College Scorecard API URL.

The other tools cover a handful of fields. Scorecard has about 3,000, so this
tool lets the model write its own query URL for anything else.
"""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import parse_qsl, urlsplit

from fastmcp import FastMCP

from scorecard_mcp.utils import (
    API_BASE_URL,
    UpstreamServiceError,
    fetch_json,
    logger,
)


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
        # The key is only ever sent to the Scorecard API origin.
        if not url.startswith(API_BASE_URL):
            return {"error": f"url must start with {API_BASE_URL}"}
        parsed = urlsplit(url)
        path = parsed.path.removeprefix(urlsplit(API_BASE_URL).path)
        logger.info("scorecard_fetch_url path=%r", path)
        params: dict[str, list[str]] = {}
        for key, value in parse_qsl(parsed.query, keep_blank_values=True):
            params.setdefault(key, []).append(value)
        try:
            return await fetch_json(path, params=params)
        except (UpstreamServiceError, ValueError) as exc:
            return {"error": str(exc)}

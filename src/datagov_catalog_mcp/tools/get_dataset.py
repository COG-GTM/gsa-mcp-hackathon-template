"""Fetch one dataset record from the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import quote

from fastmcp import FastMCP

from datagov_catalog_mcp.utils import fetch_json


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="datagov_get_dataset",
        annotations={
            "title": "Get a Data.gov dataset",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def datagov_get_dataset(
        dataset: Annotated[str, "Dataset slug or identifier from a search result."],
    ) -> dict[str, Any]:
        """Get the full catalog record for one dataset, including its files."""
        payload = await fetch_json(f"dataset/{quote(dataset, safe='')}")
        return payload["results"][0]

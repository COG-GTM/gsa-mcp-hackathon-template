"""Fetch one dataset record from the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import quote

from fastmcp import FastMCP

from datagov_catalog_mcp.utils import fetch_json


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="datagov_get_dataset",
        annotations={"title": "Get a Data.gov dataset", "readOnlyHint": True},
    )
    async def datagov_get_dataset(
        dataset: Annotated[str, "Dataset slug or identifier from a search result."],
    ) -> dict[str, Any]:
        """Get the full catalog record for one dataset, including its files.

        Freshness: the record is Data.gov's copy as of the time of the call.
        Each call queries the live catalog at https://catalog.data.gov/api/v1/;
        this server caches nothing. That is when the record was retrieved, not
        how current the dataset is: Data.gov's copy can lag the publisher.
        The dataset's own dates come from the record:
        `last_harvested_date` is when Data.gov last pulled it from the
        publisher, and `dcat.modified` is when the publisher last changed it.
        """
        payload = await fetch_json(f"dataset/{quote(dataset, safe='')}")
        return payload["results"][0]

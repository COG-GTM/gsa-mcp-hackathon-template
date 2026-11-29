"""Search the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from datagov_catalog_mcp.models import CATALOG_URL, DatasetSearchResult, DatasetSummary
from datagov_catalog_mcp.utils import fetch_json

MAX_PAGE_SIZE = 50
DESCRIPTION_LIMIT = 300


def summarize(item: dict) -> DatasetSummary:
    description = " ".join((item.get("description") or "").split())
    if len(description) > DESCRIPTION_LIMIT:
        description = description[: DESCRIPTION_LIMIT - 3] + "..."
    return DatasetSummary(
        slug=item["slug"],
        title=item["title"],
        organization=item["organization"]["name"],
        organization_slug=item["organization"]["slug"],
        description=description,
        modified=(item.get("dcat") or {}).get("modified"),
        last_harvested=item.get("last_harvested_date"),
        has_download=bool(item.get("has_download")),
        url=f"{CATALOG_URL}/dataset/{item['slug']}",
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="datagov_search_datasets",
        annotations={
            "title": "Search Data.gov datasets",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def datagov_search_datasets(
        query: Annotated[
            str,
            Field(
                min_length=1,
                max_length=200,
                description="Keywords to search for, for example 'broadband'.",
            ),
        ],
        organization: Annotated[
            str | None,
            Field(
                max_length=100,
                description="Organization slug to filter by, for example 'fcc'. "
                "Get slugs from datagov_list_organizations.",
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=MAX_PAGE_SIZE, description="Datasets per page (1-50)."),
        ] = 10,
        cursor: Annotated[
            str | None,
            Field(
                max_length=500,
                description="next_cursor from the previous page of this search.",
            ),
        ] = None,
    ) -> DatasetSearchResult:
        """Search Data.gov for datasets matching a keyword query.

        Results are ordered by relevance. An empty datasets list means the
        catalog has nothing matching the query. When has_more is true, call
        again with the same query, organization and limit, and cursor set to
        next_cursor. Relevance scores can shift between calls, so a dataset
        may appear on two pages. Compare slugs to drop repeats.
        """
        params: dict[str, str | int] = {"q": query, "per_page": limit}
        if organization:
            params["org_slug"] = organization
        if cursor:
            params["after"] = cursor
        payload = await fetch_json("search", params=params)

        datasets = [summarize(item) for item in payload.get("results", [])]
        next_cursor = payload.get("after")
        return DatasetSearchResult(
            query=query,
            datasets=datasets,
            count=len(datasets),
            has_more=next_cursor is not None,
            next_cursor=next_cursor,
        )

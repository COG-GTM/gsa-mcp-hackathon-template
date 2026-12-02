"""Search the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field, ValidationError

from datagov_catalog_mcp.tools._results import (
    MAX_SLUG_LENGTH,
    MAX_SUMMARY_CHARS,
    MAX_TITLE_CHARS,
    SLUG_PATTERN,
    DatasetSummary,
    SearchResult,
    catalog_url,
    clean_text,
    dcat_of,
    make_source,
    optional_text,
    organization_ref,
    unexpected_response,
)
from datagov_catalog_mcp.utils import fetch_json

MAX_QUERY_LENGTH = 200
MAX_LIMIT = 50
MAX_CURSOR_LENGTH = 512


def _summary(item: dict[str, Any]) -> DatasetSummary:
    dcat = dcat_of(item)
    slug = item["slug"]
    return DatasetSummary(
        slug=slug,
        title=clean_text(item["title"], MAX_TITLE_CHARS),
        organization=organization_ref(item),
        publisher=optional_text(item.get("publisher"), MAX_TITLE_CHARS),
        description=optional_text(item.get("description"), MAX_SUMMARY_CHARS),
        modified=optional_text(dcat.get("modified"), 40),
        last_harvested=optional_text(item.get("last_harvested_date"), 40),
        catalog_url=catalog_url(slug),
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
                description="Keywords to search for, for example 'broadband'.",
                min_length=1,
                max_length=MAX_QUERY_LENGTH,
            ),
        ],
        organization: Annotated[
            str | None,
            Field(
                description=(
                    "Organization slug to filter by, for example 'nasa' or 'fcc'. "
                    "Get slugs from datagov_list_organizations."
                ),
                min_length=1,
                max_length=MAX_SLUG_LENGTH,
                pattern=SLUG_PATTERN,
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(
                description=f"How many datasets to return, 1 to {MAX_LIMIT}.",
                ge=1,
                le=MAX_LIMIT,
            ),
        ] = 10,
        cursor: Annotated[
            str | None,
            Field(
                description=(
                    "`next_cursor` from an earlier result of the same search, "
                    "to get the next page."
                ),
                min_length=1,
                max_length=MAX_CURSOR_LENGTH,
                pattern=r"^[A-Za-z0-9+/_=-]+$",
            ),
        ] = None,
    ) -> SearchResult:
        """Search Data.gov for datasets matching a keyword query.

        Returns one page of matching datasets with the publisher, a short
        description, the modified date and the slug to pass to
        datagov_get_dataset. The result names its source and retrieval time.
        """
        params: dict[str, Any] = {"q": query, "per_page": limit}
        if organization:
            params["org_slug"] = organization
        if cursor:
            params["after"] = cursor
        payload = await fetch_json("search", params=params)

        try:
            datasets = [_summary(item) for item in payload["results"]]
            next_cursor = payload.get("after") if datasets else None
            if next_cursor is not None and not isinstance(next_cursor, str):
                raise TypeError("expected text")
        except (KeyError, TypeError, AttributeError, ValidationError):
            raise unexpected_response() from None

        message = None
        if not datasets:
            message = (
                "No datasets found. Try fewer or broader keywords, or remove "
                "the organization filter."
            )
        return SearchResult(
            source=make_source("search", params),
            query=query,
            organization=organization,
            count=len(datasets),
            datasets=datasets,
            next_cursor=next_cursor,
            message=message,
        )

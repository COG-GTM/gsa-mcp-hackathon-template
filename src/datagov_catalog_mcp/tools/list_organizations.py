"""List the organizations that publish datasets to Data.gov."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field, ValidationError

from datagov_catalog_mcp.tools._results import (
    MAX_SLUG_LENGTH,
    MAX_TITLE_CHARS,
    OrganizationList,
    OrganizationSummary,
    clean_text,
    make_source,
    optional_text,
    unexpected_response,
)
from datagov_catalog_mcp.utils import fetch_json

MAX_NAME_FILTER_LENGTH = 100
MAX_LIMIT = 200
MAX_OFFSET = 10_000


def _summary(item: dict[str, Any]) -> OrganizationSummary:
    count = item.get("dataset_count")
    return OrganizationSummary(
        slug=clean_text(item["slug"], MAX_SLUG_LENGTH),
        name=clean_text(item["name"], MAX_TITLE_CHARS),
        organization_type=optional_text(item.get("organization_type"), MAX_TITLE_CHARS),
        dataset_count=count if isinstance(count, int) else None,
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="datagov_list_organizations",
        annotations={
            "title": "List Data.gov organizations",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def datagov_list_organizations(
        name_contains: Annotated[
            str | None,
            Field(
                description=(
                    "Only return organizations whose name or slug contains "
                    "this text, ignoring case. For example 'census'."
                ),
                min_length=1,
                max_length=MAX_NAME_FILTER_LENGTH,
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(
                description=f"How many organizations to return, 1 to {MAX_LIMIT}.",
                ge=1,
                le=MAX_LIMIT,
            ),
        ] = MAX_LIMIT,
        offset: Annotated[
            int,
            Field(
                description="How many matching organizations to skip.",
                ge=0,
                le=MAX_OFFSET,
            ),
        ] = 0,
    ) -> OrganizationList:
        """List organizations that publish to Data.gov, with dataset counts.

        Each organization has a slug to use as the `organization` filter in
        datagov_search_datasets. The result names its source and retrieval
        time.
        """
        payload = await fetch_json("organizations")

        try:
            organizations = [_summary(item) for item in payload["organizations"]]
        except (KeyError, TypeError, AttributeError, ValidationError):
            raise unexpected_response() from None

        if name_contains:
            needle = name_contains.casefold()
            organizations = [
                org
                for org in organizations
                if needle in org.name.casefold() or needle in org.slug.casefold()
            ]
        page = organizations[offset : offset + limit]
        end = offset + len(page)
        return OrganizationList(
            source=make_source("organizations"),
            total=len(organizations),
            count=len(page),
            offset=offset,
            next_offset=end if end < len(organizations) else None,
            organizations=page,
        )

"""List the organizations that publish datasets to Data.gov."""

from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from datagov_catalog_mcp.models import Organization, OrganizationList
from datagov_catalog_mcp.utils import fetch_json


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
        limit: Annotated[
            int, Field(ge=1, le=50, description="Organizations per page (1-50).")
        ] = 25,
        offset: Annotated[
            int, Field(ge=0, description="next_offset from the previous page.")
        ] = 0,
    ) -> OrganizationList:
        """List organizations that publish to Data.gov, largest first.

        Use an organization's slug as the organization filter in
        datagov_search_datasets.
        """
        payload = await fetch_json("organizations")
        ranked = sorted(
            payload["organizations"], key=lambda o: o["dataset_count"], reverse=True
        )
        page = ranked[offset : offset + limit]
        has_more = offset + len(page) < len(ranked)
        return OrganizationList(
            organizations=[
                Organization(
                    slug=o["slug"],
                    name=o["name"],
                    organization_type=o.get("organization_type"),
                    dataset_count=o["dataset_count"],
                )
                for o in page
            ],
            count=len(page),
            total=len(ranked),
            has_more=has_more,
            next_offset=offset + len(page) if has_more else None,
        )

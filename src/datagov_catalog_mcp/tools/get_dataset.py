"""Fetch one dataset record from the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from datagov_catalog_mcp.models import CATALOG_URL, DatasetDetail, Distribution
from datagov_catalog_mcp.utils import UpstreamNotFoundError, fetch_json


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
        dataset: Annotated[
            str,
            Field(
                min_length=1,
                max_length=200,
                description="Dataset slug from datagov_search_datasets.",
            ),
        ],
    ) -> DatasetDetail:
        """Get one dataset's catalog record: description, contact, and file links.

        The record is metadata. The files it links to are hosted by the
        publishing agency, not by Data.gov.
        """
        try:
            payload = await fetch_json(f"dataset/{quote(dataset, safe='')}")
        except UpstreamNotFoundError:
            raise ToolError(
                f"No dataset with slug '{dataset}'. Use datagov_search_datasets "
                "to find the slug."
            ) from None

        item = payload["results"][0]
        dcat = item.get("dcat") or {}
        contact = dcat.get("contactPoint") or {}
        return DatasetDetail(
            slug=item["slug"],
            title=item["title"],
            organization=item["organization"]["name"],
            organization_slug=item["organization"]["slug"],
            description=item.get("description") or "",
            keywords=item.get("keyword") or [],
            access_level=item.get("access_level"),
            issued=dcat.get("issued"),
            modified=dcat.get("modified"),
            last_harvested=item.get("last_harvested_date"),
            contact_name=contact.get("fn"),
            contact_email=(contact.get("hasEmail") or "").removeprefix("mailto:")
            or None,
            landing_page=dcat.get("landingPage"),
            distributions=[
                Distribution(
                    title=d.get("title"),
                    format=d.get("format") or d.get("mediaType"),
                    url=d.get("downloadURL") or d.get("accessURL"),
                )
                for d in dcat.get("distribution") or []
            ],
            url=f"{CATALOG_URL}/dataset/{item['slug']}",
        )

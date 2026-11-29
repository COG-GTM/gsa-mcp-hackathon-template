"""Fetch one dataset record from the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from datagov_catalog_mcp.models import CATALOG_URL, DatasetDetail, Distribution
from datagov_catalog_mcp.utils import UpstreamNotFoundError, fetch_json


def _url(value) -> str | None:
    """Publishers give a landing page as a URL or as an object holding one."""
    if isinstance(value, dict):
        value = value.get("accessURL") or value.get("@id")
    return value if isinstance(value, str) else None


def _text(value) -> str | None:
    return value if isinstance(value, str) else None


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
        if isinstance(contact, list):  # some publishers list several contacts
            contact = next((c for c in contact if isinstance(c, dict)), {})
        elif not isinstance(contact, dict):
            contact = {}
        return DatasetDetail(
            slug=item["slug"],
            title=item["title"],
            organization=item["organization"]["name"],
            organization_slug=item["organization"]["slug"],
            description=item.get("description") or "",
            keywords=item.get("keyword") or [],
            identifier=_text(item.get("identifier")),
            license=_text(dcat.get("license")),
            update_frequency=_text(dcat.get("accrualPeriodicity")),
            access_level=item.get("access_level"),
            issued=dcat.get("issued"),
            modified=dcat.get("modified"),
            last_harvested=item.get("last_harvested_date"),
            contact_name=_text(contact.get("fn")),
            contact_email=(_text(contact.get("hasEmail")) or "").removeprefix("mailto:")
            or None,
            landing_page=_url(dcat.get("landingPage")),
            distributions=[
                Distribution(
                    title=_text(d.get("title")),
                    format=_text(d.get("format") or d.get("mediaType")),
                    url=_url(d.get("downloadURL") or d.get("accessURL")),
                )
                for d in dcat.get("distribution") or []
                if isinstance(d, dict)
            ],
            url=f"{CATALOG_URL}/dataset/{item['slug']}",
        )

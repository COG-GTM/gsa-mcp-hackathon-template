"""Fetch one dataset record from the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field, ValidationError

from datagov_catalog_mcp.tools._results import (
    MAX_DESCRIPTION_CHARS,
    MAX_LIST_ITEMS,
    MAX_SLUG_LENGTH,
    MAX_TITLE_CHARS,
    SLUG_PATTERN,
    Contact,
    DatasetRecord,
    Distribution,
    catalog_url,
    clean_list,
    clean_text,
    dcat_of,
    make_source,
    optional_text,
    optional_url,
    organization_ref,
    unexpected_response,
)
from datagov_catalog_mcp.utils import UpstreamServiceError, fetch_json

MAX_URL_CHARS = 2000


def _not_found(dataset: str) -> ToolError:
    return ToolError(
        f"No dataset with the slug '{dataset}' was found on Data.gov. "
        "Use datagov_search_datasets to find the right slug."
    )


def _distribution(item: dict[str, Any]) -> Distribution:
    return Distribution(
        title=optional_text(item.get("title"), MAX_TITLE_CHARS),
        format=optional_text(item.get("mediaType"), 100)
        or optional_text(item.get("format"), 100),
        download_url=optional_url(item.get("downloadURL"), MAX_URL_CHARS),
        access_url=optional_url(item.get("accessURL"), MAX_URL_CHARS),
    )


def _contact(dcat: dict[str, Any]) -> Contact | None:
    point = dcat.get("contactPoint")
    if isinstance(point, list):
        point = point[0] if point else None
    if not isinstance(point, dict):
        return None
    name = optional_text(point.get("fn"), MAX_TITLE_CHARS)
    email = optional_text(point.get("hasEmail"), MAX_TITLE_CHARS)
    if not name and not email:
        return None
    return Contact(name=name, email=email.removeprefix("mailto:") if email else None)


def _record(item: dict[str, Any], path: str) -> DatasetRecord:
    dcat = dcat_of(item)
    distributions = dcat.get("distribution")
    if not isinstance(distributions, list):
        distributions = []
    distributions = [d for d in distributions if isinstance(d, dict)]
    slug = item["slug"]
    return DatasetRecord(
        source=make_source(path),
        slug=slug,
        title=clean_text(item["title"], MAX_TITLE_CHARS),
        description=optional_text(item.get("description"), MAX_DESCRIPTION_CHARS),
        organization=organization_ref(item),
        publisher=optional_text(item.get("publisher"), MAX_TITLE_CHARS),
        identifier=optional_text(item.get("identifier"), MAX_URL_CHARS),
        access_level=optional_text(item.get("access_level"), 100),
        license=optional_url(dcat.get("license"), MAX_URL_CHARS),
        landing_page=optional_url(dcat.get("landingPage"), MAX_URL_CHARS),
        issued=optional_text(dcat.get("issued"), 40),
        modified=optional_text(dcat.get("modified"), 40),
        last_harvested=optional_text(item.get("last_harvested_date"), 40),
        keywords=clean_list(item.get("keyword")),
        themes=clean_list(item.get("theme")),
        contact=_contact(dcat),
        distributions=[_distribution(d) for d in distributions[:MAX_LIST_ITEMS]],
        distribution_count=len(distributions),
        catalog_url=catalog_url(slug),
    )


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
                description=(
                    "Dataset slug from a search result, for example 'ca-broadband-map'."
                ),
                min_length=1,
                max_length=MAX_SLUG_LENGTH,
                pattern=SLUG_PATTERN,
            ),
        ],
    ) -> DatasetRecord:
        """Get the catalog record for one dataset, including its files.

        The result names its source and retrieval time. If the slug is not
        known, the error says to search first.
        """
        path = f"dataset/{dataset}"
        try:
            payload = await fetch_json(path)
        except UpstreamServiceError as exc:
            if exc.status_code == 404:
                raise _not_found(dataset) from None
            raise

        try:
            results = payload["results"]
            if not isinstance(results, list):
                raise unexpected_response()
            if not results:
                raise _not_found(dataset)
            return _record(results[0], path)
        except (KeyError, TypeError, AttributeError, ValidationError):
            raise unexpected_response() from None

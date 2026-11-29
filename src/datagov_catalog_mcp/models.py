"""Typed return shapes for the tools.

FastMCP turns each model into the tool's output schema, so a client receives
the same keys every time and can chain calls without parsing prose.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field

CATALOG_URL = "https://catalog.data.gov"


class Source(BaseModel):
    """Where a result came from and what the model should know before using it."""

    name: str = "Data.gov catalog"
    url: str = CATALOG_URL
    publisher: str = "U.S. General Services Administration"
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    freshness: str = (
        "Data.gov copies records from each agency's own catalog. Every dataset "
        "carries last_harvested, the time Data.gov last copied it."
    )
    limitations: str = (
        "This is catalog metadata, not the data itself. Records describe "
        "datasets and link to files hosted by the publishing agency. Titles "
        "and descriptions are written by the publisher and are not reviewed "
        "by Data.gov."
    )


class DatasetSummary(BaseModel):
    slug: str = Field(description="Pass this to datagov_get_dataset.")
    title: str
    organization: str
    organization_slug: str
    description: str = Field(description="Truncated to 300 characters.")
    modified: str | None = Field(description="Last change reported by the publisher.")
    last_harvested: str | None
    has_download: bool
    url: str


class DatasetSearchResult(BaseModel):
    source: Source = Field(default_factory=Source)
    query: str
    datasets: list[DatasetSummary]
    count: int = Field(description="Number of datasets on this page.")
    has_more: bool
    next_cursor: str | None = Field(
        description="Pass as cursor to get the next page. Null on the last page."
    )


class Distribution(BaseModel):
    title: str | None
    format: str | None
    url: str | None


class DatasetDetail(BaseModel):
    source: Source = Field(default_factory=Source)
    slug: str
    title: str
    organization: str
    organization_slug: str
    description: str
    keywords: list[str]
    identifier: str | None
    license: str | None
    update_frequency: str | None = Field(
        description="How often the publisher says it updates the data, as the "
        "publisher wrote it. Often an ISO 8601 interval such as R/P1Y."
    )
    access_level: str | None
    issued: str | None
    modified: str | None
    last_harvested: str | None
    contact_name: str | None
    contact_email: str | None
    landing_page: str | None
    distributions: list[Distribution]
    url: str


class Organization(BaseModel):
    slug: str = Field(description="Pass as organization to datagov_search_datasets.")
    name: str
    organization_type: str | None
    dataset_count: int


class OrganizationList(BaseModel):
    source: Source = Field(default_factory=Source)
    organizations: list[Organization]
    count: int = Field(description="Number of organizations on this page.")
    total: int
    has_more: bool
    next_offset: int | None

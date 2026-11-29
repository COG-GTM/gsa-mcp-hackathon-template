"""Tool tests. They run offline against the recorded responses in fixtures/."""

from __future__ import annotations

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from datagov_catalog_mcp.app import mcp


async def call(name: str, arguments: dict | None = None):
    async with Client(mcp) as client:
        return await client.call_tool(name, arguments or {})


@pytest.mark.asyncio
async def test_all_tools_are_listed():
    names = {tool.name for tool in await mcp.list_tools()}
    assert names == {
        "datagov_search_datasets",
        "datagov_get_dataset",
        "datagov_list_organizations",
    }


@pytest.mark.asyncio
async def test_search_returns_structured_datasets(catalog):
    result = await call("datagov_search_datasets", {"query": "broadband", "limit": 3})
    data = result.structured_content
    assert data["count"] == 3
    first = data["datasets"][0]
    assert first["slug"] == "ca-broadband-map"
    assert first["organization"] == "State of California"
    assert first["url"] == "https://catalog.data.gov/dataset/ca-broadband-map"
    assert len(first["description"]) <= 300
    assert catalog[0].url.params["per_page"] == "3"


@pytest.mark.asyncio
async def test_results_say_where_the_data_came_from(catalog):
    result = await call("datagov_search_datasets", {"query": "broadband"})
    source = result.structured_content["source"]
    assert source["url"] == "https://catalog.data.gov"
    assert source["retrieved_at"]
    assert "last_harvested" in source["freshness"]
    assert "not the data itself" in source["limitations"]
    assert result.structured_content["datasets"][0]["last_harvested"]


@pytest.mark.asyncio
async def test_search_pages_with_a_cursor(catalog):
    page1 = await call("datagov_search_datasets", {"query": "broadband", "limit": 3})
    page1 = page1.structured_content
    assert page1["has_more"] is True

    page2 = await call(
        "datagov_search_datasets",
        {"query": "broadband", "limit": 3, "cursor": page1["next_cursor"]},
    )
    page2 = page2.structured_content
    assert catalog[1].url.params["after"] == page1["next_cursor"]
    slugs1 = {d["slug"] for d in page1["datasets"]}
    slugs2 = {d["slug"] for d in page2["datasets"]}
    assert slugs2 and not slugs1 & slugs2


@pytest.mark.asyncio
async def test_search_rejects_oversized_pages(catalog):
    with pytest.raises(ToolError):
        await call("datagov_search_datasets", {"query": "broadband", "limit": 500})
    assert catalog == []


@pytest.mark.asyncio
async def test_search_filters_by_organization(catalog):
    result = await call(
        "datagov_search_datasets", {"query": "broadband", "organization": "fcc"}
    )
    organizations = {
        d["organization_slug"] for d in result.structured_content["datasets"]
    }
    assert organizations == {"fcc"}
    assert catalog[0].url.params["org_slug"] == "fcc"


@pytest.mark.asyncio
async def test_search_with_no_matches_is_an_empty_page(catalog):
    result = await call("datagov_search_datasets", {"query": "zzqxv"})
    data = result.structured_content
    assert data["datasets"] == []
    assert data["has_more"] is False
    assert data["next_cursor"] is None


@pytest.mark.asyncio
async def test_get_dataset_returns_the_record(catalog):
    result = await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})
    data = result.structured_content
    assert data["slug"] == "ca-broadband-map"
    assert data["contact_email"] == "broadbandmapping@cpuc.ca.gov"
    assert data["distributions"][0]["format"] == "HTML"
    assert data["source"]["url"] == "https://catalog.data.gov"


@pytest.mark.asyncio
async def test_get_dataset_unknown_slug_tells_the_model_what_to_do(catalog):
    with pytest.raises(ToolError, match="Use datagov_search_datasets"):
        await call("datagov_get_dataset", {"dataset": "not-a-real-dataset-slug"})


@pytest.mark.asyncio
async def test_list_organizations_pages_by_offset(catalog):
    page1 = (await call("datagov_list_organizations", {"limit": 50})).structured_content
    assert page1["count"] == 50
    assert page1["total"] == 111
    assert page1["next_offset"] == 50
    assert page1["organizations"][0]["slug"] == "census"

    last = await call("datagov_list_organizations", {"limit": 50, "offset": 100})
    last = last.structured_content
    assert last["count"] == 11
    assert last["has_more"] is False
    assert last["next_offset"] is None


@pytest.mark.asyncio
async def test_get_dataset_accepts_a_landing_page_object(catalog):
    """Some publishers send landingPage as an object, not a URL string."""
    result = await call(
        "datagov_get_dataset",
        {"dataset": "usda-rural-development-rd-property-eligibility-broadband"},
    )
    data = result.structured_content
    assert data["landing_page"] == "http://www.sc.egov.usda.gov/data/data_files.html"
    assert data["license"]
    assert data["update_frequency"]


@pytest.mark.asyncio
async def test_get_dataset_accepts_a_list_of_contacts(catalog):
    """Some publishers send contactPoint as a list, not one object."""
    result = await call(
        "datagov_get_dataset", {"dataset": "transportation-satellite-accounts-table"}
    )
    data = result.structured_content
    assert data["contact_name"] == "Bureau of Transportation Statistics"
    assert data["contact_email"] == "bts@dot.gov"

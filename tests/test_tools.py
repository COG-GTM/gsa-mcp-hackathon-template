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
async def test_every_tool_description_has_an_as_of_freshness_note():
    tools = await mcp.list_tools()
    assert tools
    for tool in tools:
        description = " ".join((tool.description or "").split())
        assert "Freshness:" in description, tool.name
        note = description.split("Freshness:", 1)[1]
        assert "as of" in note, tool.name
        assert "https://catalog.data.gov/api/v1/" in note, tool.name


@pytest.mark.asyncio
async def test_search_lists_matching_datasets(catalog):
    result = await call("datagov_search_datasets", {"query": "broadband"})
    text = result.content[0].text
    assert "CA Broadband Map" in text
    assert "`ca-broadband-map`" in text
    assert catalog[0].url.params["q"] == "broadband"


@pytest.mark.asyncio
async def test_search_filters_by_organization(catalog):
    result = await call(
        "datagov_search_datasets", {"query": "broadband", "organization": "fcc"}
    )
    assert "Federal Communications Commission" in result.content[0].text
    assert catalog[0].url.params["org_slug"] == "fcc"


@pytest.mark.asyncio
async def test_search_with_no_matches(catalog):
    result = await call("datagov_search_datasets", {"query": "zzqxv"})
    assert result.content[0].text == "No datasets found for 'zzqxv'."


@pytest.mark.asyncio
async def test_get_dataset_returns_the_record(catalog):
    result = await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})
    assert result.structured_content["slug"] == "ca-broadband-map"
    assert result.structured_content["organization"]["slug"] == "california"


@pytest.mark.asyncio
async def test_get_dataset_unknown_slug_is_an_error(catalog):
    with pytest.raises(ToolError):
        await call("datagov_get_dataset", {"dataset": "not-a-real-dataset-slug"})


@pytest.mark.asyncio
async def test_list_organizations(catalog):
    result = await call("datagov_list_organizations")
    assert result.structured_content["total"] == 111
    assert len(result.structured_content["organizations"]) == 111

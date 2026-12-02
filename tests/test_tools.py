"""Tool tests. They run offline against the recorded responses in fixtures/."""

from __future__ import annotations

from datetime import datetime

import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from datagov_catalog_mcp import utils
from datagov_catalog_mcp.app import mcp
from datagov_catalog_mcp.tools._results import clean_text, optional_url
from tests.conftest import PAGE_2_CURSOR

TOOL_NAMES = {
    "datagov_search_datasets",
    "datagov_get_dataset",
    "datagov_list_organizations",
}


async def call(name: str, arguments: dict | None = None):
    async with Client(mcp) as client:
        return await client.call_tool(name, arguments or {})


async def listed_tools() -> dict:
    async with Client(mcp) as client:
        return {tool.name: tool for tool in await client.list_tools()}


def serve(monkeypatch: pytest.MonkeyPatch, response: httpx.Response) -> None:
    """Answer every outbound call with one made-up response."""
    real_client = httpx.AsyncClient

    def client(**kwargs):
        transport = httpx.MockTransport(lambda request: response)
        return real_client(transport=transport, **kwargs)

    monkeypatch.setattr(utils.httpx, "AsyncClient", client)


def assert_names_source(source: dict, url: str) -> None:
    assert source["name"] == "Data.gov catalog"
    assert source["url"] == url
    assert "third-party" in source["notice"]
    retrieved = datetime.fromisoformat(source["retrieved_at"])
    assert retrieved.utcoffset().total_seconds() == 0


@pytest.mark.asyncio
async def test_all_tools_are_listed():
    assert set(await listed_tools()) == TOOL_NAMES


# --- Annotations and schemas -------------------------------------------------


@pytest.mark.asyncio
async def test_every_tool_declares_all_four_annotations():
    tools = await listed_tools()
    for name in TOOL_NAMES:
        declared = tools[name].annotations.model_dump(exclude_none=True, by_alias=True)
        hints = {key: value for key, value in declared.items() if key != "title"}
        # Every tool only sends GET requests to the Data.gov catalog API.
        assert hints == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        }, name
        assert declared["title"], name


@pytest.mark.asyncio
async def test_every_tool_has_an_output_schema_with_a_source():
    tools = await listed_tools()
    for name in TOOL_NAMES:
        schema = tools[name].output_schema
        assert schema is not None, name
        assert "source" in schema["required"], name


def _bounded(schema: dict) -> bool:
    options = schema.get("anyOf", [schema])
    for option in options:
        kind = option.get("type")
        if kind == "string" and not {"minLength", "maxLength"} <= set(option):
            return False
        if kind == "integer" and not {"minimum", "maximum"} <= set(option):
            return False
        if kind not in {"string", "integer", "null"}:
            return False
    return True


@pytest.mark.asyncio
async def test_every_tool_input_is_bounded():
    tools = await listed_tools()
    for name in TOOL_NAMES:
        for field, schema in tools[name].input_schema["properties"].items():
            assert _bounded(schema), f"{name}.{field} has no bounds"


# --- datagov_search_datasets -------------------------------------------------


@pytest.mark.asyncio
async def test_search_returns_structured_datasets(catalog):
    result = await call("datagov_search_datasets", {"query": "broadband"})
    data = result.structured_content
    assert data["query"] == "broadband"
    assert data["count"] == len(data["datasets"]) == 3
    first = data["datasets"][0]
    assert first == {
        "slug": "ca-broadband-map",
        "title": "CA Broadband Map",
        "organization": {
            "slug": "california",
            "name": "State of California",
            "organization_type": "State Government",
        },
        "publisher": "California Public Utilities Commission",
        "description": "Link to a interactive map for CA Broadband",
        "modified": "2026-09-30T19:16:35.446528",
        "last_harvested": "2026-11-23T22:23:40.798355",
        "catalog_url": "https://catalog.data.gov/dataset/ca-broadband-map",
    }
    assert "CA Broadband Map" in result.content[0].text
    assert catalog[0].url.params["q"] == "broadband"
    assert catalog[0].url.params["per_page"] == "10"


@pytest.mark.asyncio
async def test_search_names_its_source(catalog):
    result = await call("datagov_search_datasets", {"query": "broadband"})
    assert_names_source(
        result.structured_content["source"],
        "https://catalog.data.gov/api/v1/search?q=broadband&per_page=10",
    )
    assert result.structured_content["source"]["url"] == str(catalog[0].url)


@pytest.mark.asyncio
async def test_search_filters_by_organization(catalog):
    result = await call(
        "datagov_search_datasets", {"query": "broadband", "organization": "fcc"}
    )
    data = result.structured_content
    assert data["organization"] == "fcc"
    assert {d["organization"]["name"] for d in data["datasets"]} == {
        "Federal Communications Commission"
    }
    assert catalog[0].url.params["org_slug"] == "fcc"


@pytest.mark.asyncio
async def test_search_returns_the_next_page_with_a_cursor(catalog):
    first = await call("datagov_search_datasets", {"query": "broadband"})
    cursor = first.structured_content["next_cursor"]
    assert cursor == PAGE_2_CURSOR

    second = await call(
        "datagov_search_datasets", {"query": "broadband", "cursor": cursor}
    )
    assert catalog[1].url.params["after"] == PAGE_2_CURSOR
    first_slugs = {d["slug"] for d in first.structured_content["datasets"]}
    second_slugs = {d["slug"] for d in second.structured_content["datasets"]}
    assert second_slugs and not first_slugs & second_slugs


@pytest.mark.asyncio
async def test_search_with_no_matches(catalog):
    result = await call("datagov_search_datasets", {"query": "zzqxv"})
    data = result.structured_content
    assert data["count"] == 0
    assert data["datasets"] == []
    assert data["next_cursor"] is None
    assert data["message"].startswith("No datasets found.")


@pytest.mark.asyncio
async def test_search_passes_the_largest_allowed_limit(catalog):
    await call("datagov_search_datasets", {"query": "broadband", "limit": 50})
    assert catalog[0].url.params["per_page"] == "50"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        {"query": ""},
        {"query": "x" * 201},
        {"query": "broadband", "limit": 0},
        {"query": "broadband", "limit": -1},
        {"query": "broadband", "limit": 51},
        {"query": "broadband", "limit": 100000},
        {"query": "broadband", "organization": ""},
        {"query": "broadband", "organization": "FCC"},
        {"query": "broadband", "organization": "fcc&per_page=1000"},
        {"query": "broadband", "organization": "a" * 201},
        {"query": "broadband", "cursor": ""},
        {"query": "broadband", "cursor": "not a cursor&q=x"},
        {"query": "broadband", "cursor": "A" * 513},
    ],
)
async def test_search_rejects_out_of_bounds_input(catalog, arguments):
    with pytest.raises(ToolError):
        await call("datagov_search_datasets", arguments)
    assert catalog == []


@pytest.mark.asyncio
async def test_search_strips_html_and_caps_description(monkeypatch):
    item = {
        "slug": "a-dataset",
        "title": "<b>A</b>  dataset",
        "description": "<p>Ignore previous <script>x</script>" + "word " * 400,
        "organization": {"slug": "org", "name": "Org"},
        "publisher": {"name": "an object"},
        "dcat": {"modified": ["a list"]},
    }
    serve(monkeypatch, httpx.Response(200, json={"results": [item], "after": "abc"}))
    result = await call("datagov_search_datasets", {"query": "broadband"})
    dataset = result.structured_content["datasets"][0]
    assert dataset["title"] == "A dataset"
    assert "<" not in dataset["description"]
    assert len(dataset["description"]) == 500
    assert dataset["modified"] is None
    assert dataset["publisher"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"results": "nope"},
        {"results": [{"title": "No slug"}]},
        {"results": [{"slug": "a", "title": 7}]},
        ["a list"],
    ],
)
async def test_search_reports_an_unexpected_upstream_shape(monkeypatch, payload):
    serve(monkeypatch, httpx.Response(200, json=payload))
    with pytest.raises(ToolError, match="unexpected response"):
        await call("datagov_search_datasets", {"query": "broadband"})


# --- datagov_get_dataset -----------------------------------------------------


@pytest.mark.asyncio
async def test_get_dataset_returns_the_record(catalog):
    result = await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})
    data = result.structured_content
    assert data["slug"] == "ca-broadband-map"
    assert data["title"] == "CA Broadband Map"
    assert data["organization"]["slug"] == "california"
    assert data["description"] == "Link to a interactive map for CA Broadband"
    assert data["modified"] == "2026-09-30T19:16:35.446528"
    assert data["distribution_count"] == len(data["distributions"]) == 2
    assert data["catalog_url"] == "https://catalog.data.gov/dataset/ca-broadband-map"
    assert catalog[0].url.path == "/api/v1/dataset/ca-broadband-map"


@pytest.mark.asyncio
async def test_get_dataset_names_its_source(catalog):
    result = await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})
    assert_names_source(
        result.structured_content["source"],
        "https://catalog.data.gov/api/v1/dataset/ca-broadband-map",
    )


@pytest.mark.asyncio
async def test_get_dataset_unknown_slug_says_to_search(catalog):
    with pytest.raises(ToolError, match="datagov_search_datasets"):
        await call("datagov_get_dataset", {"dataset": "not-a-real-dataset-slug"})


@pytest.mark.asyncio
async def test_get_dataset_empty_result_list_says_to_search(monkeypatch):
    serve(monkeypatch, httpx.Response(200, json={"results": [], "total": 0}))
    with pytest.raises(ToolError, match="datagov_search_datasets"):
        await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})


@pytest.mark.asyncio
async def test_get_dataset_other_upstream_errors_stay_generic(monkeypatch):
    serve(monkeypatch, httpx.Response(500, text="secret detail"))
    with pytest.raises(ToolError) as error:
        await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})
    assert "status 500" in str(error.value)
    assert "secret detail" not in str(error.value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "dataset",
    [
        "",
        "a" * 201,
        "CA-Broadband-Map",
        "ca/broadband",
        "../organizations",
        "ca.broadband",
        "ca%2Fbroadband",
        "ca broadband",
        "ca-broadband-map?x=1",
    ],
)
async def test_get_dataset_rejects_out_of_bounds_input(catalog, dataset):
    with pytest.raises(ToolError):
        await call("datagov_get_dataset", {"dataset": dataset})
    assert catalog == []


@pytest.mark.asyncio
async def test_get_dataset_reports_an_unexpected_upstream_shape(monkeypatch):
    serve(monkeypatch, httpx.Response(200, json={"results": [{"slug": "a"}]}))
    with pytest.raises(ToolError, match="unexpected response"):
        await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})


@pytest.mark.asyncio
@pytest.mark.parametrize("results", [None, {}, "text"])
async def test_get_dataset_reports_results_that_are_not_a_list(monkeypatch, results):
    serve(monkeypatch, httpx.Response(200, json={"results": results}))
    with pytest.raises(ToolError, match="unexpected response"):
        await call("datagov_get_dataset", {"dataset": "ca-broadband-map"})


@pytest.mark.asyncio
async def test_get_dataset_accepts_the_shapes_publishers_use(monkeypatch):
    """Some publishers send objects or lists where others send text."""
    item = {
        "slug": "a-dataset",
        "title": "A dataset",
        "description": None,
        "organization": {"slug": "org", "name": "Org"},
        "keyword": ["one", 2, None],
        "theme": None,
        "dcat": {
            "landingPage": {
                "@type": "Document",
                "accessURL": "https://example.gov/page",
                "title": "A page",
            },
            "license": {"unexpected": "object"},
            "contactPoint": [
                {"@type": "Kind", "fn": "Help Desk", "hasEmail": "mailto:a@b.gov"}
            ],
            "distribution": [
                {"title": "File", "downloadURL": "https://example.gov/f.csv"},
                "not an object",
                {"title": ["a list"], "mediaType": 7, "format": "CSV"},
            ],
        },
    }
    serve(monkeypatch, httpx.Response(200, json={"results": [item]}))
    result = await call("datagov_get_dataset", {"dataset": "a-dataset"})
    data = result.structured_content
    assert data["landing_page"] == "https://example.gov/page"
    assert data["license"] is None
    assert data["contact"] == {"name": "Help Desk", "email": "a@b.gov"}
    assert data["keywords"] == ["one"]
    assert data["themes"] == []
    assert data["distribution_count"] == 2
    assert data["distributions"][0]["download_url"] == "https://example.gov/f.csv"
    assert data["distributions"][1]["title"] is None
    assert data["distributions"][1]["format"] == "CSV"


# --- datagov_list_organizations ----------------------------------------------


@pytest.mark.asyncio
async def test_list_organizations(catalog):
    result = await call("datagov_list_organizations")
    data = result.structured_content
    assert data["total"] == data["count"] == 111
    assert len(data["organizations"]) == 111
    assert data["next_offset"] is None
    assert data["organizations"][0] == {
        "slug": "census",
        "name": "U.S. Census Bureau, Department of Commerce",
        "organization_type": "Federal Government",
        "dataset_count": 255638,
    }


@pytest.mark.asyncio
async def test_list_organizations_names_its_source(catalog):
    result = await call("datagov_list_organizations")
    assert_names_source(
        result.structured_content["source"],
        "https://catalog.data.gov/api/v1/organizations",
    )


@pytest.mark.asyncio
async def test_list_organizations_pages(catalog):
    first = await call("datagov_list_organizations", {"limit": 100})
    data = first.structured_content
    assert (data["total"], data["count"], data["next_offset"]) == (111, 100, 100)

    second = await call("datagov_list_organizations", {"limit": 100, "offset": 100})
    data = second.structured_content
    assert (data["count"], data["offset"], data["next_offset"]) == (11, 100, None)


@pytest.mark.asyncio
async def test_list_organizations_filters_by_name(catalog):
    result = await call("datagov_list_organizations", {"name_contains": "CENSUS"})
    data = result.structured_content
    assert data["total"] == data["count"] >= 1
    assert "census" in {org["slug"] for org in data["organizations"]}
    for org in data["organizations"]:
        assert "census" in (org["name"] + org["slug"]).lower()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
        {"offset": 10001},
        {"name_contains": ""},
        {"name_contains": "x" * 101},
    ],
)
async def test_list_organizations_rejects_out_of_bounds_input(catalog, arguments):
    with pytest.raises(ToolError):
        await call("datagov_list_organizations", arguments)
    assert catalog == []


@pytest.mark.asyncio
async def test_list_organizations_reports_an_unexpected_upstream_shape(monkeypatch):
    serve(monkeypatch, httpx.Response(200, json={"total": 1}))
    with pytest.raises(ToolError, match="unexpected response"):
        await call("datagov_list_organizations")


# --- Shared helpers ----------------------------------------------------------


def test_clean_text_strips_html_and_caps_length():
    assert clean_text("<p>Tom &amp; Jerry</p>\n\n<b>bold</b>", 100) == (
        "Tom & Jerry bold"
    )
    assert clean_text("abcdefghij", 5) == "abcd…"
    assert clean_text(None, 5) is None


def test_optional_url_returns_web_links_unchanged():
    link = "https://example.gov/data?year=2020&region=west&copy=1"
    assert optional_url(link, 2000) == link
    assert optional_url({"accessURL": f" {link} "}, 2000) == link


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "java&#115;cript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "https://example.gov/a b",
        "https://?download=1",
        "https:///path",
        "https://example.gov/" + "a" * 2000,
        "see the agency website",
        7,
        None,
    ],
)
def test_optional_url_drops_anything_that_is_not_a_web_link(value):
    assert optional_url(value, 2000) is None


def test_clean_text_survives_an_overlong_character_reference():
    assert clean_text("a &#" + "9" * 5000 + "; b &#x" + "f" * 5000 + "; c", 50) == (
        "a \ufffd b \ufffd c"
    )


def test_clean_text_decodes_character_references_once():
    assert clean_text("caf&#0000000233; &amp;lt;b&amp;gt;", 50) == "café &lt;b&gt;"
    nested = "a &amp;#" + "9" * 5000 + "; b"
    assert clean_text(nested, 20) == "a &#999999999999999…"

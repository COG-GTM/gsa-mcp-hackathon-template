"""Tool tests against recorded College Scorecard responses."""

from __future__ import annotations

from fastmcp import Client

from scorecard_mcp.app import mcp


async def call(tool: str, arguments: dict) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments)
    return result.data


async def call_data(tool: str, arguments: dict) -> dict:
    """Call a tool and return what is inside the untrusted-data envelope."""
    return (await call(tool, arguments))["data"]


async def test_search_schools_returns_shaped_results(scorecard_api):
    scorecard_api.add("search_georgetown")

    result = await call_data(
        "scorecard_search_schools", {"name": "Georgetown", "per_page": 2}
    )

    assert result["total"] == 4
    assert result["has_more"] is True
    assert result["schools"][0] == {
        "id": 131496,
        "name": "Georgetown University",
        "city": "Washington",
        "state": "DC",
        "website": "https://www.georgetown.edu/",
        "undergraduate_enrollment": 7569,
    }


async def test_search_schools_sends_state_filter(scorecard_api):
    scorecard_api.add("search_georgetown_dc")

    result = await call_data(
        "scorecard_search_schools", {"name": "Georgetown", "state": "DC"}
    )

    sent = scorecard_api.requests[0].url.params
    assert sent["school.name"] == "Georgetown"
    assert sent["school.state"] == "DC"
    assert result["total"] == 1
    assert result["has_more"] is False


async def test_get_school_returns_details(scorecard_api):
    scorecard_api.add("school_131496")

    result = await call_data("scorecard_get_school", {"school_id": "131496"})

    assert result["name"] == "Georgetown University"
    assert result["ownership"] == "private nonprofit"
    assert result["admission_rate"] == 0.1291
    assert result["tuition_in_state"] == 71338
    assert result["median_earnings_10_years"] == 110516


async def test_upstream_error_is_returned_as_error(scorecard_api):
    scorecard_api.add("error_403_api_key_invalid")

    result = await call("scorecard_get_school", {"school_id": "131496"})

    assert result == {"error": "Upstream service returned status 403."}


async def test_get_school_fields_builds_the_request_server_side(scorecard_api):
    scorecard_api.add("fields_131496")

    result = await call_data(
        "scorecard_get_school_fields",
        {"school_id": 131496, "fields": ["net_price", "median_debt"]},
    )

    request = scorecard_api.requests[0]
    assert request.url.host == "api.data.gov"
    assert request.url.params["id"] == "131496"
    assert request.url.params["fields"] == (
        "id,school.name,latest.cost.avg_net_price.overall,"
        "latest.aid.median_debt.completers.overall"
    )
    assert result == {
        "id": 131496,
        "name": "Georgetown University",
        "net_price": 33661,
        "median_debt": 14746,
    }

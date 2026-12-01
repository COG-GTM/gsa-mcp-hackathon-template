"""Search the Data.gov catalog."""

from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP

from datagov_catalog_mcp.utils import fetch_json


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="datagov_search_datasets",
        annotations={
            "title": "Search Data.gov datasets",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def datagov_search_datasets(
        query: Annotated[str, "Keywords to search for, for example 'broadband'."],
        organization: Annotated[
            str | None,
            "Organization slug to filter by, for example 'nasa' or 'fcc'.",
        ] = None,
        limit: Annotated[int, "How many datasets to return."] = 10,
    ) -> str:
        """Search Data.gov for datasets matching a keyword query.

        Returns a Markdown list of matching datasets with the publisher and
        the slug to pass to datagov_get_dataset.

        Freshness: results are Data.gov's copy as of the time of the call.
        Each call queries the live catalog at https://catalog.data.gov/api/v1/;
        this server caches nothing. That is when the list was retrieved, not
        how current each dataset is: Data.gov's copy can lag the publisher.
        The list carries no dates. Call datagov_get_dataset for a dataset's
        own dates.
        """
        params = {"q": query, "per_page": limit}
        if organization:
            params["org_slug"] = organization
        payload = await fetch_json("search", params=params)

        results = payload["results"]
        if not results:
            return f"No datasets found for '{query}'."

        lines = [f"# Data.gov datasets matching '{query}'", ""]
        for item in results:
            publisher = item["organization"]["name"]
            lines.append(f"- **{item['title']}** ({publisher}) `{item['slug']}`")
        return "\n".join(lines)

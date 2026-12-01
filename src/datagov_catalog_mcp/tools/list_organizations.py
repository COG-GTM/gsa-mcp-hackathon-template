"""List the organizations that publish datasets to Data.gov."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from datagov_catalog_mcp.utils import fetch_json


def register(mcp: FastMCP) -> None:
    @mcp.tool(name="datagov_list_organizations")
    async def datagov_list_organizations() -> dict[str, Any]:
        """List every organization on Data.gov with its dataset count.

        Freshness: the counts are Data.gov's own as of the time of the call.
        Each call queries the live catalog at https://catalog.data.gov/api/v1/;
        this server caches nothing. That is when the counts were retrieved;
        the response carries no date of its own.
        """
        return await fetch_json("organizations")

"""List the organizations that publish datasets to Data.gov."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from datagov_catalog_mcp.utils import fetch_json


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="datagov_list_organizations",
        annotations={
            "title": "List Data.gov organizations",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
    )
    async def datagov_list_organizations() -> dict[str, Any]:
        """List every organization on Data.gov with its dataset count."""
        return await fetch_json("organizations")

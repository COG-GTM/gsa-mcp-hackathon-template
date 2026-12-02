"""MCP server entry point.

Keep this file THIN. It only:
  1. creates the FastMCP instance,
  2. registers tools / prompts / resources / routes from the submodules, and
  3. decides which transport to run (stdio locally vs. HTTP when deployed).

All real logic lives in the submodules:
  - tools/      one file per tool (each exposes `register(mcp)`)
  - prompts/    reusable conversation starters
  - resources/  static/semi-static data the client can read directly
  - routes.py   HTTP-only infrastructure (health check, etc.)
  - config.py   settings loaded from env vars / .env
  - transport.py  HTTP path, stateless mode, bind host, Host / Origin allow-list
  - utils.py    shared HTTP client for the catalog API
"""

from __future__ import annotations

import os

from fastmcp import FastMCP

from datagov_catalog_mcp.config import settings
from datagov_catalog_mcp.prompts import register_prompts
from datagov_catalog_mcp.resources import register_resources
from datagov_catalog_mcp.routes import register_routes
from datagov_catalog_mcp.tools import register_tools
from datagov_catalog_mcp.transport import bind_host, http_options

mcp = FastMCP(
    name="Data.gov Catalog",
    instructions=(
        "Search the Data.gov catalog of open government datasets. "
        "Use datagov_search_datasets to find datasets, datagov_get_dataset "
        "for one dataset's details, and datagov_list_organizations to see "
        "which agencies publish to the catalog."
    ),
)

# Wire up everything the server exposes. Each aggregator lives in its submodule.
register_tools(mcp)
register_prompts(mcp)
register_resources(mcp)
register_routes(mcp)


def main() -> None:
    """Start the server, choosing a transport based on the environment.

    Precedence:
      1. A platform-injected port (Databricks `DATABRICKS_APP_PORT` or a generic
         `PORT`) → run HTTP on that port. Cloud hosts set this for you.
      2. `MCP_TRANSPORT=streamable-http` in the environment → run HTTP on
         `MCP_HOST`:`MCP_PORT` (see config.py / .env).
      3. Otherwise → stdio, which is how local clients (Claude Desktop, Claude
         Code, Zed) launch the server as a subprocess.

    HTTP mode always serves stateless Streamable HTTP on `/mcp` and checks the
    Host and Origin headers (see transport.py).
    """
    platform_port = os.getenv("DATABRICKS_APP_PORT") or os.getenv("PORT")

    if platform_port:
        mcp.run(
            host=bind_host(platform=True),
            port=int(platform_port),
            **http_options(platform=True),
        )
    elif settings.mcp_transport == "streamable-http":
        mcp.run(
            host=bind_host(platform=False),
            port=settings.mcp_port,
            **http_options(platform=False),
        )
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

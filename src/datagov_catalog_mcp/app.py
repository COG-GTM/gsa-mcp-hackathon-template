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
  - utils.py    shared HTTP client for the catalog API
"""

from __future__ import annotations

import os

import uvicorn
from fastmcp import FastMCP

from datagov_catalog_mcp.config import settings
from datagov_catalog_mcp.prompts import register_prompts
from datagov_catalog_mcp.resources import register_resources
from datagov_catalog_mcp.routes import register_routes
from datagov_catalog_mcp.tools import register_tools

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


PROBE_PATHS = {"/health", "/version"}


def http_app():
    """Build the HTTP app with Host and Origin checks on.

    FastMCP ships with these checks off. Without them, a web page on any site
    can point a visitor's browser at this server (DNS rebinding), and the MCP
    specification requires servers to validate Origin for that reason.

    A request whose Host is not on the allowlist gets 421 Misdirected Request.
    A request whose Origin is not on the allowlist gets 403. localhost is
    always allowed.
    """
    guarded = mcp.http_app(
        host_origin_protection=True,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    )

    async def app(scope, receive, send):
        # Platform health checks call the container by IP address, not by
        # hostname. The probe routes return no MCP data, so they skip the
        # Host check. The Origin check still applies to them.
        if scope["type"] == "http" and scope["path"] in PROBE_PATHS:
            headers = [(k, v) for k, v in scope["headers"] if k != b"host"]
            scope = {**scope, "headers": [(b"host", b"localhost"), *headers]}
        await guarded(scope, receive, send)

    return app


def main() -> None:
    """Run the server, choosing a transport based on the environment.

    A platform port (PORT or DATABRICKS_APP_PORT) or
    MCP_TRANSPORT=streamable-http serves HTTP. Otherwise the server runs over
    stdio, which is how local clients launch it.
    """
    platform_port = os.getenv("DATABRICKS_APP_PORT") or os.getenv("PORT")

    if platform_port:
        uvicorn.run(http_app(), host="0.0.0.0", port=int(platform_port))
    elif settings.mcp_transport == "streamable-http":
        uvicorn.run(http_app(), host=settings.mcp_host, port=settings.mcp_port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

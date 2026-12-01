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
  - models.py   Pydantic models & enums for tool parameters
  - utils.py    shared helpers (HTTP client, formatting, pagination)
"""

from __future__ import annotations

import logging
import os

from fastmcp import FastMCP

from scorecard_mcp.config import settings
from scorecard_mcp.prompts import register_prompts
from scorecard_mcp.resources import register_resources
from scorecard_mcp.routes import register_routes
from scorecard_mcp.tools import register_tools

logging.basicConfig(level=settings.log_level)

mcp = FastMCP(
    name="College Scorecard MCP Server",
    instructions=(
        "Look up U.S. colleges in the Department of Education's College "
        "Scorecard: search by name and state, then get admission rate, "
        "tuition, completion rate and median earnings for a school."
    ),
)

# Wire up everything the server exposes. Each aggregator lives in its submodule.
register_tools(mcp)
register_prompts(mcp)
register_resources(mcp)
register_routes(mcp)


def transport_security() -> dict:
    """Host and Origin checks for the HTTP transport.

    FastMCP ships with these checks off. Without them, a web page on any site
    can point a visitor's browser at this server (DNS rebinding) and call its
    tools. The MCP specification requires servers to validate Origin for that
    reason.

    A request whose Host is not on the allowlist gets 421 Misdirected Request.
    A request whose Origin is not on the allowlist gets 403. localhost and the
    address the server is listening on are always allowed, which is how
    platform health checks reach it.
    """
    return {
        "host_origin_protection": True,
        "allowed_hosts": settings.allowed_hosts,
        "allowed_origins": settings.allowed_origins,
    }


def main() -> None:
    """Start the server, choosing a transport based on the environment.

    Precedence:
      1. A platform-injected port (Databricks `DATABRICKS_APP_PORT` or a generic
         `PORT`) → run HTTP on that port. Cloud hosts set this for you.
      2. `MCP_TRANSPORT=streamable-http` in the environment → run HTTP on
         `MCP_HOST`:`MCP_PORT` (see config.py / .env).
      3. Otherwise → stdio, which is how local clients (Claude Desktop, Claude
         Code, Zed) launch the server as a subprocess.
    """
    platform_port = os.getenv("DATABRICKS_APP_PORT") or os.getenv("PORT")

    if platform_port:
        mcp.run(
            transport="http",
            host="0.0.0.0",
            port=int(platform_port),
            **transport_security(),
        )
    elif settings.mcp_transport == "streamable-http":
        mcp.run(
            transport="streamable-http",
            host=settings.mcp_host,
            port=settings.mcp_port,
            **transport_security(),
        )
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

"""Custom HTTP routes for the MCP server.

These are only active when the server runs over HTTP. They sit alongside the
`/mcp` endpoint on the same app.

  /live     the process is up. Point the platform's restart check here.
  /health   the process is up and can reach Data.gov. A gateway or registry
            polls this to decide whether to send traffic or show the server
            as available.
  /version  the running version.
"""

from __future__ import annotations

import asyncio
import time

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from datagov_catalog_mcp import __version__
from datagov_catalog_mcp.utils import UpstreamServiceError, fetch_json

SERVICE = "datagov-catalog-mcp"
UPSTREAM_CHECK_TIMEOUT = 3.0
# One upstream check serves every poll for this long, so that health polling
# does not become load on Data.gov.
UPSTREAM_CHECK_TTL = 15.0

_last_check: tuple[float, bool] | None = None
_check_lock = asyncio.Lock()


async def upstream_reachable() -> bool:
    """Whether Data.gov's catalog answers and reports its search index up."""
    global _last_check
    # One check at a time: polls that arrive together share one upstream call.
    async with _check_lock:
        now = time.monotonic()
        if _last_check and now - _last_check[0] < UPSTREAM_CHECK_TTL:
            return _last_check[1]
        try:
            body = await fetch_json("opensearch/health", timeout=UPSTREAM_CHECK_TIMEOUT)
            ok = isinstance(body, dict) and body.get("status") in ("green", "yellow")
        except UpstreamServiceError:
            ok = False
        _last_check = (now, ok)
        return ok


def reset_upstream_check() -> None:
    global _last_check
    _last_check = None


def register_routes(mcp: FastMCP) -> None:
    """Register custom HTTP routes with the server."""

    @mcp.custom_route("/live", methods=["GET"])
    async def live(request: Request) -> JSONResponse:
        return JSONResponse({"status": "alive", "service": SERVICE})

    @mcp.custom_route("/health", methods=["GET"])
    async def health_check(request: Request) -> JSONResponse:
        if await upstream_reachable():
            return JSONResponse(
                {"status": "healthy", "service": SERVICE, "upstream": "reachable"}
            )
        return JSONResponse(
            {"status": "unhealthy", "service": SERVICE, "upstream": "unreachable"},
            status_code=503,
        )

    @mcp.custom_route("/version", methods=["GET"])
    async def version(request: Request) -> JSONResponse:
        return JSONResponse({"version": __version__})

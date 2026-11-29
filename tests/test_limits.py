"""Timeout and rate limit tests. Offline."""

from __future__ import annotations

import httpx
import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from datagov_catalog_mcp import utils
from datagov_catalog_mcp.app import mcp
from datagov_catalog_mcp.config import settings
from datagov_catalog_mcp.rate_limit import ToolRateLimit


@pytest.fixture
def slow_catalog(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Make every outbound call time out, and record the client settings."""
    seen: list[dict] = []
    real_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    def client(**kwargs):
        seen.append(kwargs)
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(utils.httpx, "AsyncClient", client)
    return seen


@pytest.mark.asyncio
async def test_upstream_timeout_is_a_clear_tool_error(slow_catalog, monkeypatch):
    monkeypatch.setattr(settings, "upstream_timeout_seconds", 10.0)
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match="did not respond within 10 seconds"):
            await client.call_tool("datagov_search_datasets", {"query": "broadband"})
    assert slow_catalog[0]["timeout"] == 10.0


@pytest.mark.asyncio
async def test_tool_calls_over_the_burst_are_refused():
    server = FastMCP("limited")
    server.add_middleware(ToolRateLimit(calls_per_second=0.001, burst=2))

    @server.tool
    def ping() -> str:
        return "pong"

    async with Client(server) as client:
        await client.call_tool("ping")
        await client.call_tool("ping")
        with pytest.raises(ToolError, match="Rate limit reached"):
            await client.call_tool("ping")
        # Listing tools is not a tool call and is never limited.
        assert [tool.name for tool in await client.list_tools()] == ["ping"]


def test_the_server_has_the_rate_limit_installed():
    assert any(isinstance(m, ToolRateLimit) for m in mcp.middleware)


def test_a_zero_burst_is_refused_at_startup():
    from pydantic import ValidationError

    from datagov_catalog_mcp.config import Settings

    with pytest.raises(ValidationError):
        Settings(tool_call_burst=0)

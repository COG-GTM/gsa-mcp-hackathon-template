"""The /mcp endpoint is an OAuth 2.1 resource server (MCP spec 2026-07-28)."""

from __future__ import annotations

import httpx
import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from case_status_server.app import mcp
from case_status_server.auth import build_auth
from mocks.idp import app as idp

RESOURCE = "http://localhost:8080/mcp"
METADATA_URL = "http://localhost:8080/.well-known/oauth-protected-resource/mcp"
LIST_TOOLS = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/list",
    "params": {
        "_meta": {
            "io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientCapabilities": {},
        }
    },
}
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": "2026-07-28",
}


def token(audience: str = RESOURCE, lifetime: int = 300) -> str:
    return idp.mint_token(
        subject="public-jordan",
        audience=audience,
        scope="cases:read",
        client_id="demo-mcp-client",
        lifetime=lifetime,
        extra={"door": "public"},
    )


@pytest.fixture(autouse=True)
def keys_from_mock_idp(monkeypatch):
    """Fetch the signing keys from the mock identity provider in process."""
    jwks_client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=idp.app))
    monkeypatch.setattr(mcp, "auth", build_auth(jwks_client))


@pytest.fixture
async def http():
    """Plain HTTP client against the server's app, for inspecting refusals."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp.http_app()),
        base_url="http://localhost:8080",
    ) as client:
        yield client


async def get_status_as_mcp_client(bearer: str) -> dict:
    """Call a tool the way an MCP client does, over HTTP, with this token."""
    app = mcp.http_app()
    transport = StreamableHttpTransport(
        RESOURCE,
        auth=bearer,
        httpx_client_factory=lambda **kwargs: httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), **kwargs
        ),
    )
    async with app.router.lifespan_context(app), Client(transport) as client:
        result = await client.call_tool(
            "case_get_status", {"case_id": "CS-2026-000123"}
        )
    return result.structured_content


async def post(http, bearer: str | None) -> httpx.Response:
    headers = dict(HEADERS)
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    return await http.post("/mcp", json=LIST_TOOLS, headers=headers)


async def test_protected_resource_metadata_names_resource_and_issuer(http):
    document = (await http.get("/.well-known/oauth-protected-resource/mcp")).json()
    assert document["resource"] == RESOURCE
    assert document["authorization_servers"] == ["http://localhost:9000"]
    assert document["scopes_supported"] == ["cases:read", "cases:write"]


async def test_missing_token_is_401_and_points_to_the_metadata(http):
    response = await post(http, None)
    assert response.status_code == 401
    assert f'resource_metadata="{METADATA_URL}"' in response.headers["www-authenticate"]


async def test_token_for_another_audience_is_401(http):
    response = await post(http, token(audience="http://localhost:9100"))
    assert response.status_code == 401


async def test_expired_token_is_401(http):
    response = await post(http, token(lifetime=-60))
    assert response.status_code == 401


async def test_token_signed_by_someone_else_is_401(http):
    forged = token()[:-8] + "AAAAAAAA"
    assert (await post(http, forged)).status_code == 401


async def test_valid_token_can_call_a_tool():
    result = await get_status_as_mcp_client(token())
    assert result["status"] == "received"


async def test_audience_is_checked_on_every_request(http):
    """A good token on one request does not open the door for the next."""
    await get_status_as_mcp_client(token())
    assert (
        await post(http, token(audience="http://localhost:9100"))
    ).status_code == 401
    assert (await post(http, None)).status_code == 401

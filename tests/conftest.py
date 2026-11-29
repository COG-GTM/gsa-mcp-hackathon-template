"""Shared fixtures. Every test runs offline.

The mock case status API and the mock identity provider are mounted in
process, so no socket is opened and no external account is needed.
"""

from __future__ import annotations

import httpx
import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from case_status_server import upstream_identity, utils
from case_status_server.app import mcp
from case_status_server.auth import build_auth
from mocks.case_api import app as case_api
from mocks.idp import app as idp


@pytest.fixture(autouse=True)
def offline_case_api(monkeypatch):
    """Route the server's upstream calls to the in-process mock case API."""
    case_api.reset()
    monkeypatch.setattr(utils, "_transport", httpx.ASGITransport(app=case_api.app))

    async def jwks_from_mock_idp():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=idp.app), base_url=idp.issuer()
        ) as client:
            return (await client.get("/jwks")).json()

    monkeypatch.setattr(case_api, "fetch_jwks", jwks_from_mock_idp)
    monkeypatch.setattr(
        upstream_identity, "_transport", httpx.ASGITransport(app=idp.app)
    )
    yield
    case_api.reset()


@pytest.fixture
async def idp_client():
    """HTTP client bound to the in-process mock identity provider."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=idp.app), base_url=idp.issuer()
    ) as client:
        yield client


MCP_RESOURCE = "http://localhost:8080/mcp"


@pytest.fixture(autouse=True)
def keys_from_mock_idp(monkeypatch):
    """Let the server fetch the identity provider's signing keys in process."""
    jwks_client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=idp.app))
    monkeypatch.setattr(mcp, "auth", build_auth(jwks_client))


@pytest.fixture
def sign_in():
    """Sign in as an identity from the mock and return (token, call).

    ``call(tool, arguments)`` calls a tool the way an MCP client does: over
    HTTP, with the token in the Authorization header.
    """

    def _sign_in(subject: str, scope: str = "cases:read cases:write"):
        door = idp.USERS.get(subject, idp.CLIENTS.get(subject, {})).get("door")
        token = idp.mint_token(
            subject=subject,
            audience=MCP_RESOURCE,
            scope=scope,
            client_id="demo-mcp-client",
            extra={"door": door},
        )

        async def call(tool: str, arguments: dict | None = None) -> dict:
            app = mcp.http_app()
            transport = StreamableHttpTransport(
                MCP_RESOURCE,
                auth=token,
                httpx_client_factory=lambda **kwargs: httpx2.AsyncClient(
                    transport=httpx2.ASGITransport(app=app), **kwargs
                ),
            )
            async with app.router.lifespan_context(app), Client(transport) as client:
                result = await client.call_tool(
                    tool, arguments or {}, raise_on_error=False
                )
            return result.structured_content or {"error": result.content[0].text}

        return token, call

    return _sign_in

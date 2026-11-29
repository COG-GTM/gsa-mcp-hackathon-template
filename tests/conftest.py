"""Shared fixtures. Every test runs offline.

The mock case status API and the mock identity provider are mounted in
process, so no socket is opened and no external account is needed.
"""

from __future__ import annotations

import httpx
import pytest

from case_status_server import upstream_identity, utils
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


@pytest.fixture
def sign_in(monkeypatch):
    """Make the current request's caller a given identity from the mock."""

    def _sign_in(subject: str, scope: str = "cases:read cases:write") -> str:
        door = idp.USERS.get(subject, idp.CLIENTS.get(subject, {})).get("door")
        token = idp.mint_token(
            subject=subject,
            audience=MCP_RESOURCE,
            scope=scope,
            client_id="demo-mcp-client",
            extra={"door": door},
        )
        monkeypatch.setattr(upstream_identity, "caller_token", lambda: token)
        return token

    return _sign_in

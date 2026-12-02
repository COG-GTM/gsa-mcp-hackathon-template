"""Shared fixtures. Every test runs offline.

The mock case status API and the mock identity provider are mounted in
process, so no socket is opened and no external account is needed.
"""

from __future__ import annotations

import os

import httpx
import pytest

# The server refuses to start without a service key, so set the mock's key
# before anything imports the server's settings. Tests never use a real key.
os.environ["CASE_API_KEY"] = "local-dev-service-key"

from case_status_server import utils  # noqa: E402
from mocks.case_api import app as case_api  # noqa: E402
from mocks.idp import app as idp  # noqa: E402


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
    yield
    case_api.reset()


@pytest.fixture
async def idp_client():
    """HTTP client bound to the in-process mock identity provider."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=idp.app), base_url=idp.issuer()
    ) as client:
        yield client

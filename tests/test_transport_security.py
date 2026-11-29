"""Host and Origin checks on the HTTP transport.

The app is driven in process. `in_a_container` gives it the listening address
it has when deployed (the container's own IP address), so the only hostnames
it accepts are localhost, that address and the configured allowlist.
"""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from datagov_catalog_mcp import app as server
from datagov_catalog_mcp.config import settings

CONTAINER_IP = "10.0.3.7"
HOSTNAME = "datagov-catalog-mcp.app.cloud.gov"
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


def in_a_container(app):
    async def wrapper(scope, receive, send):
        if scope["type"] == "http":
            scope["server"] = (CONTAINER_IP, 8080)
        await app(scope, receive, send)

    return wrapper


def initialize(host: str, origin: str | None = None):
    headers = dict(MCP_HEADERS)
    if origin:
        headers["Origin"] = origin
    app = in_a_container(server.mcp.http_app(**server.transport_security()))
    with TestClient(app, base_url=f"https://{host}") as client:
        return client.post("/mcp", json=INITIALIZE, headers=headers)


@pytest.fixture(autouse=True)
def no_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test from the defaults, whatever is in the local .env."""
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "")
    monkeypatch.setattr(settings, "mcp_allowed_origins", "")


@pytest.fixture
def allowlisted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mcp_allowed_hosts", HOSTNAME)
    monkeypatch.setattr(settings, "mcp_allowed_origins", "https://agent.example.gov")


def test_hostname_not_on_the_allowlist_gets_421():
    response = initialize(HOSTNAME)
    assert response.status_code == 421
    assert response.text == "Misdirected Request"


def test_allowlisted_hostname_is_served(allowlisted):
    response = initialize(HOSTNAME)
    assert response.status_code == 200
    assert '"serverInfo"' in response.text


def test_other_hostnames_still_get_421(allowlisted):
    assert initialize("attacker.example").status_code == 421


def test_localhost_always_works():
    assert initialize("localhost:8080").status_code == 200


def test_foreign_origin_gets_403(allowlisted):
    response = initialize(HOSTNAME, origin="https://evil.example")
    assert response.status_code == 403
    assert response.text == "Forbidden Origin"


def test_allowlisted_origin_is_served(allowlisted):
    response = initialize(HOSTNAME, origin="https://agent.example.gov")
    assert response.status_code == 200


def test_own_https_origin_is_served_behind_a_tls_proxy(allowlisted):
    """The router ends TLS, so the server sees http while the page is https."""
    app = in_a_container(server.mcp.http_app(**server.transport_security()))
    with TestClient(app, base_url=f"http://{HOSTNAME}") as client:
        response = client.post(
            "/mcp",
            json=INITIALIZE,
            headers={**MCP_HEADERS, "Origin": f"https://{HOSTNAME}"},
        )
    assert response.status_code == 200


def test_health_check_by_container_ip_is_served():
    app = in_a_container(server.mcp.http_app(**server.transport_security()))
    with TestClient(app, base_url=f"http://{CONTAINER_IP}:8080") as client:
        assert client.get("/health").status_code == 200

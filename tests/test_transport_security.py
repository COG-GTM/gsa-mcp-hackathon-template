"""Host and Origin checks on the HTTP transport.

The app is driven in process. `bound_like_a_container` makes it see the same
listening address it has in a deployed container (0.0.0.0:8080), so the only
hostnames it accepts are localhost and the configured allowlist.
"""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from datagov_catalog_mcp import app as server
from datagov_catalog_mcp.config import settings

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


def bound_like_a_container(app):
    async def wrapper(scope, receive, send):
        if scope["type"] == "http":
            scope["server"] = ("0.0.0.0", 8080)
        await app(scope, receive, send)

    return wrapper


def initialize(host: str, origin: str | None = None):
    headers = dict(MCP_HEADERS)
    if origin:
        headers["Origin"] = origin
    app = bound_like_a_container(server.http_app())
    with TestClient(app, base_url=f"https://{host}") as client:
        return client.post("/mcp", json=INITIALIZE, headers=headers)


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


def test_health_probe_by_ip_address_is_not_blocked():
    app = bound_like_a_container(server.http_app())
    with TestClient(app, base_url="http://10.0.3.7:8080") as client:
        assert client.get("/health").status_code == 200
        assert client.post("/mcp", json=INITIALIZE).status_code == 421


def test_health_probe_still_checks_origin():
    app = bound_like_a_container(server.http_app())
    with TestClient(app, base_url="http://10.0.3.7:8080") as client:
        response = client.get("/health", headers={"Origin": "https://evil.example"})
        assert response.status_code == 403

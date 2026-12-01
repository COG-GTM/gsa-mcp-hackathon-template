"""Host and Origin checks on the HTTP transport.

The app is driven in process. `in_a_container` gives it the listening address
it has when deployed (the container's own IP address), so the only hostnames
it accepts are localhost, that address and the configured allowlist.
"""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from scorecard_mcp import app as server
from scorecard_mcp.config import settings

CONTAINER_IP = "10.0.3.7"
HOSTNAME = "scorecard-mcp-server.app.cloud.gov"
AGENT_ORIGIN = "https://agent.example.gov"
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


def http_app():
    """The app as main() serves it."""
    security = getattr(server, "transport_security", dict)()
    return in_a_container(server.mcp.http_app(**security))


def initialize(host: str, origin: str | None = None):
    """Send initialize as the platform router does: plain HTTP after TLS ends."""
    headers = dict(MCP_HEADERS)
    if origin:
        headers["Origin"] = origin
    with TestClient(http_app(), base_url=f"http://{host}") as client:
        return client.post("/mcp", json=INITIALIZE, headers=headers)


@pytest.fixture(autouse=True)
def no_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test from the defaults, whatever is in the local .env."""
    for name in ("mcp_allowed_hosts", "mcp_allowed_origins"):
        if hasattr(settings, name):
            monkeypatch.setattr(settings, name, "")


@pytest.fixture
def allowlisted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mcp_allowed_hosts", HOSTNAME)
    monkeypatch.setattr(settings, "mcp_allowed_origins", AGENT_ORIGIN)


def test_web_page_on_another_site_cannot_call_a_local_server():
    response = initialize("localhost:8080", origin="https://attacker.example")
    assert response.status_code == 403
    assert "serverInfo" not in response.text


def test_rebound_hostname_is_refused():
    """DNS rebinding: attacker.example resolves to this server's address."""
    response = initialize("attacker.example")
    assert response.status_code == 421
    assert "serverInfo" not in response.text


def test_hostname_not_on_the_allowlist_gets_421():
    assert initialize(HOSTNAME).status_code == 421


def test_other_hostnames_still_get_421(allowlisted):
    assert initialize("attacker.example").status_code == 421


def test_other_origins_still_get_403(allowlisted):
    response = initialize(HOSTNAME, origin="https://attacker.example")
    assert response.status_code == 403


def test_allowlisted_hostname_is_served(allowlisted):
    response = initialize(HOSTNAME)
    assert response.status_code == 200
    assert '"serverInfo"' in response.text


def test_allowlisted_origins_are_served(allowlisted):
    assert initialize(HOSTNAME, origin=AGENT_ORIGIN).status_code == 200
    assert initialize(HOSTNAME, origin=f"https://{HOSTNAME}").status_code == 200


@pytest.mark.parametrize("name", ["mcp_allowed_hosts", "mcp_allowed_origins"])
@pytest.mark.parametrize("pattern", ["*", "*.app.cloud.gov", "https://*", "[a-z]"])
def test_wildcards_are_refused(
    monkeypatch: pytest.MonkeyPatch, name: str, pattern: str
):
    monkeypatch.setattr(settings, name, pattern)
    with pytest.raises(ValueError, match="wildcards are not allowed"):
        server.transport_security()


def test_bracketed_ipv6_host_is_not_a_wildcard(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "mcp_allowed_hosts", "[2001:db8::1]:8080")
    assert initialize("[2001:db8::1]:8080").status_code == 200
    assert initialize("[2001:db8::3]:8080").status_code == 421


@pytest.mark.parametrize(
    "env",
    [{"PORT": "8080"}, {"MCP_TRANSPORT": "streamable-http"}],
    ids=["platform", "streamable-http"],
)
def test_both_http_start_paths_turn_the_check_on(
    monkeypatch: pytest.MonkeyPatch, env: dict
):
    for name in ("PORT", "DATABRICKS_APP_PORT"):
        monkeypatch.delenv(name, raising=False)
    if "PORT" in env:
        monkeypatch.setenv("PORT", env["PORT"])
    else:
        monkeypatch.setattr(settings, "mcp_transport", env["MCP_TRANSPORT"])
    calls = []
    monkeypatch.setattr(server.mcp, "run", lambda **kwargs: calls.append(kwargs))

    server.main()

    assert calls[0]["host_origin_protection"] is True
    assert "allowed_hosts" in calls[0] and "allowed_origins" in calls[0]


def test_clients_that_send_no_origin_still_work():
    response = initialize("localhost:8080")
    assert response.status_code == 200
    assert '"serverInfo"' in response.text


def test_health_check_reaches_the_listening_address():
    with TestClient(http_app(), base_url=f"http://{CONTAINER_IP}:8080") as client:
        assert client.get("/health").status_code == 200

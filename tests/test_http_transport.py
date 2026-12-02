"""HTTP transport behavior: Origin and Host checks, stateless mode, the `/mcp`
path, and the bind address. Runs the real ASGI app in-process, with no socket.
"""

from __future__ import annotations

import json
from pathlib import Path

import fastmcp
import pytest
from starlette.testclient import TestClient

from datagov_catalog_mcp import app as app_module
from datagov_catalog_mcp import transport
from datagov_catalog_mcp.app import mcp
from datagov_catalog_mcp.config import Settings

LOCAL = "http://localhost:8000"
MCP_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}
TOOLS_LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def make_client(
    platform: bool = False, base_url: str = LOCAL, **overrides
) -> TestClient:
    options = transport.http_options(platform, make_settings(**overrides))
    return TestClient(mcp.http_app(**options), base_url=base_url)


def post_mcp(client: TestClient, **headers: str):
    return client.post("/mcp", json=TOOLS_LIST, headers={**MCP_HEADERS, **headers})


def tool_names(response) -> set[str]:
    body = response.text
    if "text/event-stream" in response.headers["content-type"]:
        body = next(
            line.removeprefix("data:")
            for line in body.splitlines()
            if line.startswith("data:")
        )
    return {tool["name"] for tool in json.loads(body)["result"]["tools"]}


@pytest.fixture(autouse=True)
def no_platform_env(monkeypatch):
    for name in (
        "VCAP_APPLICATION",
        "MCP_HOST",
        "MCP_PORT",
        "MCP_ALLOWED_HOSTS",
        "MCP_ALLOWED_ORIGINS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(fastmcp.settings, "http_host_origin_protection", "auto")
    monkeypatch.setattr(fastmcp.settings, "http_allowed_hosts", None)
    monkeypatch.setattr(fastmcp.settings, "http_allowed_origins", None)


# ── Origin ────────────────────────────────────────────────────────────────────


def test_foreign_origin_is_rejected_with_403():
    with make_client() as client:
        response = post_mcp(client, Origin="https://evil.example")
    assert response.status_code == 403


def test_foreign_origin_is_rejected_on_a_platform_with_no_host_list():
    with make_client(platform=True, base_url="http://mcp.example.gov") as client:
        response = post_mcp(client, Origin="https://evil.example")
    assert response.status_code == 403


def test_request_without_origin_is_served():
    with make_client() as client:
        response = post_mcp(client)
    assert response.status_code == 200


def test_other_loopback_origin_is_rejected_unless_listed():
    other = "http://localhost:3000"
    with make_client() as client:
        assert post_mcp(client, Origin=other).status_code == 403
        assert post_mcp(client, Origin="http://127.0.0.1:3000").status_code == 403
    with make_client(mcp_allowed_origins=other) as client:
        assert post_mcp(client, Origin=other).status_code == 200


def test_loopback_origin_matching_normalizes_ports_and_ipv6():
    with make_client(base_url="http://localhost") as client:
        assert post_mcp(client, Origin="http://localhost").status_code == 200
        response = post_mcp(client, Host="localhost:80", Origin="http://localhost")
        assert response.status_code == 200
    listed = "http://localhost:80,http://[::1]:3000,http://127.0.0.1:5*"
    with make_client(mcp_allowed_origins=listed) as client:
        assert post_mcp(client, Origin="http://localhost").status_code == 200
        assert post_mcp(client, Origin="http://[::1]:3000").status_code == 200
        assert post_mcp(client, Origin="http://[::1]:3001").status_code == 403
        assert post_mcp(client, Origin="http://127.0.0.1:5173").status_code == 200


def test_same_origin_is_served():
    with make_client() as client:
        response = post_mcp(client, Origin=LOCAL)
    assert response.status_code == 200


def test_listed_origin_is_served_and_unlisted_is_not():
    with make_client(mcp_allowed_origins="https://chat.example.gov") as client:
        assert post_mcp(client, Origin="https://chat.example.gov").status_code == 200
        assert post_mcp(client, Origin="https://other.example.gov").status_code == 403


# ── Host ──────────────────────────────────────────────────────────────────────


def test_unknown_host_is_rejected_with_421():
    with make_client() as client:
        response = post_mcp(client, Host="evil.example:8000")
    assert response.status_code == 421


def test_listed_host_is_served_and_unlisted_is_not():
    allowed = "datagov-catalog-mcp.apps.internal"
    with make_client(platform=True, mcp_allowed_hosts=allowed) as client:
        assert post_mcp(client, Host=f"{allowed}:8080").status_code == 200
        assert post_mcp(client, Host="evil.example").status_code == 421


def test_cloud_foundry_routes_are_allowed_hosts(monkeypatch):
    monkeypatch.setenv(
        "VCAP_APPLICATION",
        json.dumps({"application_uris": ["datagov-catalog-mcp.apps.internal"]}),
    )
    assert transport.allowed_hosts(True, make_settings()) == [
        "datagov-catalog-mcp.apps.internal"
    ]


def test_explicit_host_list_replaces_cloud_foundry_routes(monkeypatch):
    public = "datagov-catalog-mcp.app.cloud.gov"
    internal = "datagov-catalog-mcp.apps.internal"
    monkeypatch.setenv("VCAP_APPLICATION", json.dumps({"application_uris": [public]}))
    config = make_settings(mcp_allowed_hosts=internal)
    assert transport.allowed_hosts(True, config) == [internal]
    with make_client(platform=True, mcp_allowed_hosts=internal) as client:
        assert post_mcp(client, Host=public).status_code == 421
        assert post_mcp(client, Host=internal).status_code == 200


def test_platform_with_no_host_list_accepts_any_host():
    assert transport.allowed_hosts(True, make_settings()) == ["*"]
    assert transport.allowed_hosts(False, make_settings()) == []


def test_fastmcp_strict_protection_keeps_host_check_on_a_platform(monkeypatch):
    monkeypatch.setattr(fastmcp.settings, "http_host_origin_protection", True)
    assert transport.allowed_hosts(True, make_settings()) == []
    with make_client(platform=True) as client:
        assert post_mcp(client, Host="attacker.example").status_code == 421
        assert post_mcp(client).status_code == 200


def test_explicit_bind_name_is_an_allowed_host():
    named = make_settings(mcp_host="mcp.lan")
    assert transport.allowed_hosts(False, named) == ["mcp.lan"]
    assert transport.allowed_hosts(False, make_settings(mcp_host="0.0.0.0")) == []
    with make_client(mcp_host="mcp.lan") as client:
        assert post_mcp(client, Host="mcp.lan:8000").status_code == 200


def test_fastmcp_allow_lists_are_honored(monkeypatch):
    monkeypatch.setattr(fastmcp.settings, "http_allowed_hosts", ["mcp.example.gov"])
    monkeypatch.setattr(
        fastmcp.settings, "http_allowed_origins", ["https://chat.example.gov"]
    )
    assert transport.allowed_hosts(True, make_settings()) == ["mcp.example.gov"]
    with make_client(platform=True) as client:
        ok = post_mcp(client, Host="mcp.example.gov", Origin="https://chat.example.gov")
        assert ok.status_code == 200
        assert post_mcp(client, Host="evil.example").status_code == 421


def test_health_probe_skips_the_host_check():
    with make_client() as client:
        response = client.get("/health", headers={"Host": "10.0.0.7:8080"})
        assert response.status_code == 200
        assert (
            client.get("/version", headers={"Host": "10.0.0.7:8080"}).status_code == 421
        )


# ── Stateless mode and path ───────────────────────────────────────────────────


def test_two_requests_with_no_shared_session_both_succeed():
    """No initialize handshake and no session header, on two separate clients."""
    for _ in range(2):
        with make_client() as client:
            response = post_mcp(client)
        assert response.status_code == 200
        assert "mcp-session-id" not in response.headers
        assert "datagov_search_datasets" in tool_names(response)


def test_stateless_mode_and_path_are_set_in_the_repository():
    options = transport.http_options(False, make_settings())
    assert options["stateless_http"] is True
    assert options["path"] == "/mcp"
    assert options["transport"] == "http"


def test_mcp_is_served_only_on_the_mcp_path():
    with make_client() as client:
        assert post_mcp(client).status_code == 200
        assert client.post("/", json=TOOLS_LIST, headers=MCP_HEADERS).status_code == 404
        # Stateless mode has no server-to-client stream to open.
        assert client.get("/mcp", headers=MCP_HEADERS).status_code == 405


# ── Bind address ──────────────────────────────────────────────────────────────


def test_local_http_binds_to_loopback_by_default():
    assert make_settings().mcp_host == "127.0.0.1"
    assert transport.bind_host(False, make_settings()) == "127.0.0.1"


def test_platform_binds_to_all_interfaces_unless_host_is_set():
    assert transport.bind_host(True, make_settings()) == "0.0.0.0"
    assert transport.bind_host(True, make_settings(mcp_host="10.0.0.7")) == "10.0.0.7"


@pytest.mark.parametrize(
    ("env", "host", "port"),
    [
        ({"PORT": "8080"}, "0.0.0.0", 8080),
        ({"DATABRICKS_APP_PORT": "8000"}, "0.0.0.0", 8000),
    ],
)
def test_main_runs_stateless_http_on_the_platform_port(monkeypatch, env, host, port):
    for name in ("PORT", "DATABRICKS_APP_PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(fastmcp.settings, "http_allowed_hosts", None)
    monkeypatch.setattr(fastmcp.settings, "http_allowed_origins", None)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(transport, "settings", make_settings())
    calls = []
    monkeypatch.setattr(app_module.mcp, "run", lambda **kwargs: calls.append(kwargs))

    app_module.main()

    (kwargs,) = calls
    assert (kwargs["host"], kwargs["port"]) == (host, port)
    assert kwargs["path"] == "/mcp"
    assert kwargs["stateless_http"] is True
    assert kwargs["middleware"][0].cls is transport.HostOriginGuard


# ── Deployment file ───────────────────────────────────────────────────────────


def test_cloud_gov_manifest_declares_only_an_internal_route():
    manifest = (Path(__file__).parent.parent / "manifest.yaml").read_text()
    routes = [
        line.split("route:", 1)[1].strip()
        for line in manifest.splitlines()
        if line.strip().startswith("- route:")
    ]
    assert routes, "manifest.yaml declares no route line"
    assert all(route.endswith(".apps.internal") for route in routes)

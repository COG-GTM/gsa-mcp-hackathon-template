"""Gateway readiness: one test group per checklist item that code can check."""

from __future__ import annotations

import json
import re
from pathlib import Path

import jsonschema
import pytest
from starlette.testclient import TestClient

from datagov_catalog_mcp import __version__, routes, utils
from datagov_catalog_mcp.app import HTTP_OPTIONS, mcp

ROOT = Path(__file__).parent.parent
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}
PLACEHOLDER = re.compile(r"example|placeholder|your[-_ ]|todo|changeme", re.I)


@pytest.fixture(autouse=True)
def fresh_upstream_check():
    routes.reset_upstream_check()


@pytest.fixture
def client():
    with TestClient(mcp.http_app(**HTTP_OPTIONS)) as test_client:
        yield test_client


# 1. Health endpoint reflects upstream reachability


def test_health_is_200_when_datagov_answers(catalog, client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["upstream"] == "reachable"
    assert catalog[0].url.path == "/api/v1/opensearch/health"


def test_health_is_503_when_datagov_is_down(monkeypatch, client):
    async def down(*args, **kwargs):
        raise utils.UpstreamServiceError("down")

    monkeypatch.setattr(routes, "fetch_json", down)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["upstream"] == "unreachable"


def test_live_does_not_depend_on_datagov(monkeypatch, client):
    async def down(*args, **kwargs):
        raise utils.UpstreamServiceError("down")

    monkeypatch.setattr(routes, "fetch_json", down)
    assert client.get("/live").status_code == 200


def test_health_polling_does_not_hammer_datagov(catalog, client):
    for _ in range(5):
        client.get("/health")
    assert len(catalog) == 1


# 2. Streamable HTTP on /mcp with no state in one replica


def test_any_replica_can_answer_a_request_it_has_never_seen(client):
    """A tools/list with no initialize and no session works, and none is issued."""
    response = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers=MCP_HEADERS,
    )
    assert response.status_code == 200
    assert "datagov_search_datasets" in response.text
    assert "mcp-session-id" not in response.headers


# 4. server.json is complete


def test_server_json_is_complete_with_no_placeholders():
    text = (ROOT / "server.json").read_text()
    server = json.loads(text)
    for field in ("name", "description", "version", "repository"):
        assert server[field]
    assert server.get("remotes") or server.get("packages")
    assert server["version"] == __version__
    assert not PLACEHOLDER.search(text.replace("$schema", ""))
    assert "GSA-TTS" not in server["name"]


# 5. Tool annotations match what the code does


@pytest.mark.asyncio
async def test_every_tool_declares_honest_annotations():
    tools = await mcp.list_tools()
    assert len(tools) == 3
    for tool in tools:
        hints = tool.annotations
        # Every tool here only sends GET requests to Data.gov.
        assert hints.read_only_hint is True, tool.name
        assert hints.destructive_hint is False, tool.name
        assert hints.idempotent_hint is True, tool.name


def test_the_server_can_only_send_get_requests():
    source = (ROOT / "src/datagov_catalog_mcp/utils.py").read_text()
    assert re.findall(r'client\.stream\(\s*"(\w+)"', source) == ["GET"]
    assert not re.search(r"\.(post|put|patch|delete)\(", source)


# 6. SECURITY.md gives a way to report


def test_security_md_gives_a_reporting_link():
    text = (ROOT / "SECURITY.md").read_text()
    assert "/security/advisories/new" in text
    assert "Technology Transformation Services" not in text


# 7. Version, changelog, deprecation plan


def test_version_changelog_and_deprecation_plan_exist():
    assert f"## {__version__} " in (ROOT / "CHANGELOG.md").read_text()
    assert "60 days" in (ROOT / "DEPRECATION.md").read_text()


# Registry listing


def test_registry_entry_meets_the_registry_schema():
    schema = json.loads((ROOT / "registry/catalog.schema.json").read_text())
    entry = json.loads((ROOT / "registry/catalog-entry.json").read_text())
    jsonschema.validate({"version": "1.0", "servers": [entry]}, schema)

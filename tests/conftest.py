"""Offline test support: serve recorded Data.gov responses instead of the network.

The files in tests/fixtures/ are real responses recorded from
https://catalog.data.gov/api/v1/. No test in this suite opens a socket.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from datagov_catalog_mcp import utils

FIXTURES = Path(__file__).parent / "fixtures"
PAGE_2_CURSOR = json.loads((FIXTURES / "search_broadband_page1.json").read_text())[
    "after"
]


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _route(request: httpx.Request) -> httpx.Response:
    path = request.url.path.removeprefix("/api/v1/")
    params = request.url.params
    if path == "search":
        if params.get("q") != "broadband":
            name = "search_no_results.json"
        elif params.get("org_slug") == "fcc":
            name = "search_broadband_fcc.json"
        elif params.get("after") == PAGE_2_CURSOR:
            name = "search_broadband_page2.json"
        else:
            name = "search_broadband_page1.json"
        return httpx.Response(200, json=load_fixture(name))
    if path == "dataset/ca-broadband-map":
        return httpx.Response(200, json=load_fixture("dataset_ca_broadband_map.json"))
    if path == "dataset/usda-rural-development-rd-property-eligibility-broadband":
        return httpx.Response(200, json=load_fixture("dataset_usda_broadband.json"))
    if path == "dataset/transportation-satellite-accounts-table":
        return httpx.Response(200, json=load_fixture("dataset_contact_list.json"))
    if path.startswith("dataset/"):
        return httpx.Response(404, json=load_fixture("dataset_not_found.json"))
    if path == "organizations":
        return httpx.Response(200, json=load_fixture("organizations.json"))
    return httpx.Response(404, json={"message": "Not Found"})


@pytest.fixture
def catalog(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    """Route outbound calls to the recorded fixtures and record each request."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _route(request)

    real_client = httpx.AsyncClient

    def client(**kwargs):
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(utils.httpx, "AsyncClient", client)
    return requests


@pytest.fixture(autouse=True)
def full_rate_limit_bucket():
    """Start every test with a full rate limit bucket on the shared server."""
    from datagov_catalog_mcp.app import mcp
    from datagov_catalog_mcp.rate_limit import ToolRateLimit

    for middleware in mcp.middleware:
        if isinstance(middleware, ToolRateLimit):
            middleware.refill()

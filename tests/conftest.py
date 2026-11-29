"""Shared test setup: replay recorded College Scorecard responses offline.

Fixtures in tests/fixtures/ were recorded from the live API with DEMO_KEY.
No test makes a network call.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from scorecard_mcp import utils
from scorecard_mcp.quota import quota

FIXTURES = Path(__file__).parent / "fixtures"
TEST_KEY = "test-key-3f9a1c7e5b2d4f6a8c0e"


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


class RecordedApi:
    """Serve recorded responses and remember every request the server sent."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.queue: list[httpx.Response | None] = []

    def add(self, name: str, headers: dict[str, str] | None = None) -> None:
        recorded = load_fixture(name)["response"]
        self.queue.append(
            httpx.Response(
                recorded["status"],
                headers={**recorded["headers"], **(headers or {})},
                json=recorded["json"],
            )
        )

    def fail_next(self) -> None:
        """Make the next request fail the way a dropped connection does."""
        self.queue.append(None)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.queue:
            raise AssertionError(f"Unexpected request: {request.url.path}")
        response = self.queue.pop(0)
        if response is None:
            raise httpx.ConnectError(f"connection failed: {request.url}")
        return response


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Each test starts with a known key and no remembered quota."""
    monkeypatch.setenv("DATA_GOV_API_KEY", TEST_KEY)
    monkeypatch.setenv("DATA_GOV_API_KEY_FILE", "")  # also overrides a local .env
    quota.__init__()


@pytest.fixture
def scorecard_api(monkeypatch) -> RecordedApi:
    api = RecordedApi()
    real_client = httpx.AsyncClient

    def client(**kwargs: Any) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(api.handler), **kwargs)

    monkeypatch.setattr(utils.httpx, "AsyncClient", client)
    return api

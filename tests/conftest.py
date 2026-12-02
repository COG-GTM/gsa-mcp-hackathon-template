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

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


class RecordedApi:
    """Serve recorded responses and remember every request the server sent."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.queue: list[httpx.Response | Exception] = []

    def add(self, name: str) -> None:
        recorded = load_fixture(name)["response"]
        self.queue.append(
            httpx.Response(
                recorded["status"],
                headers=recorded["headers"],
                json=recorded["json"],
            )
        )

    def add_connect_error(self) -> None:
        self.queue.append(httpx.ConnectError("connection refused"))

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.queue:
            raise AssertionError(f"Unexpected request: {request.url.path}")
        recorded = self.queue.pop(0)
        if isinstance(recorded, Exception):
            raise recorded
        return recorded


@pytest.fixture
def scorecard_api(monkeypatch) -> RecordedApi:
    api = RecordedApi()
    real_client = httpx.AsyncClient

    def client(**kwargs: Any) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(api.handler), **kwargs)

    monkeypatch.setattr(utils.httpx, "AsyncClient", client)
    return api

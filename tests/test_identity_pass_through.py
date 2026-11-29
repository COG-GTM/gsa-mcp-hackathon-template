"""Upstream calls carry the caller's identity, never the caller's token."""

from __future__ import annotations

import httpx
import jwt
import pytest
from fastmcp import Client

from case_status_server import utils
from case_status_server.app import mcp
from mocks.case_api import app as case_api


class Recorder(httpx.AsyncBaseTransport):
    """Passes requests to the mock case API and keeps a copy of each one."""

    def __init__(self) -> None:
        self.inner = httpx.ASGITransport(app=case_api.app)
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return await self.inner.handle_async_request(request)


@pytest.fixture
def upstream(monkeypatch) -> Recorder:
    recorder = Recorder()
    monkeypatch.setattr(utils, "_transport", recorder)
    return recorder


async def call(name: str, arguments: dict | None = None) -> dict:
    async with Client(mcp) as client:
        result = await client.call_tool(name, arguments or {})
    return result.structured_content


async def test_the_clients_token_is_never_forwarded(sign_in, upstream):
    client_token = sign_in("public-jordan")

    await call("case_search")
    await call("case_get_status", {"case_id": "CS-2026-000123"})
    await call("case_add_note", {"case_id": "CS-2026-000123", "text": "Hello."})

    assert len(upstream.requests) == 3
    for request in upstream.requests:
        sent = request.headers["authorization"].removeprefix("Bearer ")
        assert sent != client_token
        assert client_token not in str(request.headers)
        assert client_token not in str(request.url)
        assert client_token.encode() not in request.content
        assert "x-api-key" not in request.headers


async def test_the_upstream_token_is_addressed_to_the_case_api(sign_in, upstream):
    client_token = sign_in("public-jordan")
    await call("case_get_status", {"case_id": "CS-2026-000123"})

    sent = upstream.requests[0].headers["authorization"].removeprefix("Bearer ")
    before = jwt.decode(client_token, options={"verify_signature": False})
    after = jwt.decode(sent, options={"verify_signature": False})
    assert before["aud"] == "http://localhost:8080/mcp"
    assert after["aud"] == "http://localhost:9100"
    assert after["sub"] == before["sub"] == "public-jordan"
    assert after["act"] == {"sub": "case-status-mcp-server"}


async def test_the_case_api_sees_the_real_caller(sign_in):
    sign_in("staff-casey")
    await call("case_get_status", {"case_id": "CS-2026-000123"})
    assert case_api.ACCESS_LOG[-1]["subject"] == "staff-casey"
    assert case_api.ACCESS_LOG[-1]["via"] == "case-status-mcp-server"


async def test_each_caller_sees_only_what_they_are_approved_for(sign_in):
    sign_in("public-jordan")
    assert (await call("case_search"))["total"] == 3

    sign_in("staff-casey")
    staff = await call("case_search", {"pagination": {"limit": 100}})
    assert {case["program"] for case in staff["items"]} == {"benefits", "grants"}

    sign_in("status-agent", scope="cases:read")
    agent = await call("case_search")
    assert {case["program"] for case in agent["items"]} == {"permits"}

    sign_in("public-sam")
    assert "error" in await call("case_get_status", {"case_id": "CS-2026-000123"})


async def test_no_caller_means_no_upstream_call(upstream):
    result = await call("case_search")
    assert result["error"] == "Sign in to use the case system."
    assert upstream.requests == []

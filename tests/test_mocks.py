"""Tests for the mock identity provider and the mock case status API."""

from __future__ import annotations

import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest

from mocks.case_api import app as case_api
from mocks.idp import app as idp

MCP_RESOURCE = "http://localhost:8080/mcp"
EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS_TOKEN = "urn:ietf:params:oauth:token-type:access_token"


async def login(idp_client, user: str, scope: str = "cases:read") -> str:
    """Run authorization code with PKCE for a user and return the token."""
    verifier = "test-verifier-" + "x" * 40
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    redirect = "http://localhost:8976/callback"
    response = await idp_client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": "demo-mcp-client",
            "redirect_uri": redirect,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": MCP_RESOURCE,
            "scope": scope,
            "login_hint": user,
        },
    )
    code = parse_qs(urlsplit(response.headers["location"]).query)["code"][0]
    response = await idp_client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "client_id": "demo-mcp-client",
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": redirect,
        },
    )
    return response.json()["access_token"]


async def exchange(idp_client, subject_token: str) -> httpx.Response:
    return await idp_client.post(
        "/token",
        auth=("case-status-mcp-server", "mock-mcp-server-secret"),
        data={
            "grant_type": EXCHANGE,
            "subject_token": subject_token,
            "subject_token_type": ACCESS_TOKEN,
            "audience": case_api.audience(),
        },
    )


@pytest.fixture
async def api():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=case_api.app),
        base_url="http://localhost:9100",
    ) as client:
        yield client


def claims(token: str) -> dict:
    return jwt.decode(token, options={"verify_signature": False})


@pytest.mark.parametrize(
    ("user", "door"), [("public-jordan", "public"), ("staff-casey", "staff")]
)
async def test_person_token_is_bound_to_one_audience(idp_client, user, door):
    token = claims(await login(idp_client, user))
    assert token["aud"] == MCP_RESOURCE
    assert token["sub"] == user
    assert token["door"] == door


async def test_agent_gets_its_own_service_identity(idp_client):
    response = await idp_client.post(
        "/token",
        auth=("status-agent", "mock-status-agent-secret"),
        data={"grant_type": "client_credentials", "resource": MCP_RESOURCE},
    )
    token = claims(response.json()["access_token"])
    assert token["sub"] == "status-agent"
    assert token["door"] == "service"
    assert token["scope"] == "cases:read"


async def test_wrong_pkce_verifier_is_rejected(idp_client):
    response = await idp_client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "client_id": "demo-mcp-client",
            "code": "not-a-code",
            "code_verifier": "wrong",
            "redirect_uri": "http://localhost:8976/callback",
        },
    )
    assert response.json()["error"] == "invalid_grant"


async def test_token_exchange_changes_audience_and_keeps_the_subject(idp_client):
    original = await login(idp_client, "public-jordan")
    exchanged = (await exchange(idp_client, original)).json()["access_token"]
    assert exchanged != original
    token = claims(exchanged)
    assert token["aud"] == case_api.audience()
    assert token["sub"] == "public-jordan"
    assert token["act"] == {"sub": "case-status-mcp-server"}


async def test_token_exchange_rejects_a_token_for_another_audience(idp_client):
    stray = idp.mint_token(
        subject="public-jordan",
        audience="https://other.example.gov",
        scope="cases:read",
        client_id="demo-mcp-client",
    )
    assert (await exchange(idp_client, stray)).json()["error"] == "invalid_grant"


async def test_api_rejects_missing_and_wrong_audience_credentials(idp_client, api):
    assert (await api.get("/v1/cases")).status_code == 401
    for_mcp_server = await login(idp_client, "public-jordan")
    response = await api.get(
        "/v1/cases", headers={"Authorization": f"Bearer {for_mcp_server}"}
    )
    assert response.status_code == 401


async def test_api_applies_prior_approval_per_caller(idp_client, api):
    async def visible(user: str) -> list[dict]:
        token = (await exchange(idp_client, await login(idp_client, user))).json()
        response = await api.get(
            "/v1/cases",
            headers={"Authorization": f"Bearer {token['access_token']}"},
        )
        return response.json()["results"]

    assert len(await visible("public-jordan")) == 3
    staff = await visible("staff-casey")
    assert {case["program"] for case in staff} == {"benefits", "grants"}

    everything = await api.get("/v1/cases", headers={"X-Api-Key": case_api.api_key()})
    assert everything.json()["total"] == 14

"""Mock identity provider for local runs and tests.

A small OAuth 2.1 authorization server that stands in for whatever an agency
puts in front of this MCP server. It issues signed JSON Web Tokens (JWTs) and
supports three grants:

  - authorization_code with Proof Key for Code Exchange (PKCE), for a person.
    There is no login page: pass ``login_hint=<user id>`` and it signs that
    user in. Which "front door" the user came through (Login.gov for the
    public, an agency identity provider backed by Personal Identity
    Verification cards for staff) is data in identities.json, not code.
  - client_credentials, for an agent with its own service identity.
  - token exchange (RFC 8693), for a resource server that needs a second
    token to call an upstream API on behalf of the caller.

Every token carries exactly one audience. The signing key is generated at
startup and published at /jwks, so no key material is stored in the repository.

This is a test double. Do not deploy it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.routing import Route

TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:access_token"
KEY_ID = "mock-idp-key-1"

IDENTITIES = json.loads((Path(__file__).parent / "identities.json").read_text())
USERS: dict[str, dict[str, Any]] = IDENTITIES["users"]
CLIENTS: dict[str, dict[str, Any]] = IDENTITIES["clients"]

_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_codes: dict[str, dict[str, Any]] = {}


def issuer() -> str:
    return os.getenv("IDP_ISSUER", "http://localhost:9000")


def token_lifetime() -> int:
    return int(os.getenv("IDP_TOKEN_LIFETIME_SECONDS", "300"))


def mint_token(
    *,
    subject: str,
    audience: str,
    scope: str,
    client_id: str,
    extra: dict[str, Any] | None = None,
    lifetime: int | None = None,
) -> str:
    """Sign an access token (RFC 9068 claims) with a single audience."""
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": issuer(),
        "sub": subject,
        "aud": audience,
        "iat": now,
        "exp": now + (token_lifetime() if lifetime is None else lifetime),
        "jti": secrets.token_urlsafe(12),
        "client_id": client_id,
        "scope": scope,
        **(extra or {}),
    }
    return jwt.encode(claims, _private_key, algorithm="RS256", headers={"kid": KEY_ID})


def _identity_claims(user_id: str) -> dict[str, Any]:
    user = USERS[user_id]
    return {k: user[k] for k in ("door", "email", "acr", "amr")}


def _error(code: str, description: str, status: int = 400) -> JSONResponse:
    return JSONResponse(
        {"error": code, "error_description": description}, status_code=status
    )


def _token_response(token: str, scope: str, **extra: Any) -> JSONResponse:
    body = {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": token_lifetime(),
        "scope": scope,
        **extra,
    }
    return JSONResponse(body, headers={"Cache-Control": "no-store"})


def _granted_scope(requested: str | None, allowed: list[str]) -> str:
    wanted = requested.split() if requested else allowed
    return " ".join(s for s in wanted if s in allowed)


def _authenticate_client(form: Any, request: Request) -> tuple[str, dict] | None:
    """Return (client_id, client) for client_secret_basic or client_secret_post."""
    client_id, secret = form.get("client_id"), form.get("client_secret")
    header = request.headers.get("authorization", "")
    if header.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(header[6:]).decode()
            client_id, _, secret = decoded.partition(":")
        except ValueError:
            return None
    client = CLIENTS.get(client_id or "")
    if client is None:
        return None
    if client["type"] == "confidential" and not secrets.compare_digest(
        secret or "", client["secret"]
    ):
        return None
    return client_id, client


async def metadata(request: Request) -> JSONResponse:
    base = issuer()
    return JSONResponse(
        {
            "issuer": base,
            "authorization_endpoint": f"{base}/authorize",
            "token_endpoint": f"{base}/token",
            "jwks_uri": f"{base}/jwks",
            "response_types_supported": ["code"],
            "grant_types_supported": [
                "authorization_code",
                "client_credentials",
                TOKEN_EXCHANGE,
            ],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": [
                "client_secret_basic",
                "client_secret_post",
                "none",
            ],
            "scopes_supported": ["cases:read", "cases:write"],
        }
    )


async def jwks(request: Request) -> JSONResponse:
    key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(_private_key.public_key()))
    key.update({"kid": KEY_ID, "use": "sig", "alg": "RS256"})
    return JSONResponse({"keys": [key]})


async def authorize(request: Request):
    q = request.query_params
    client = CLIENTS.get(q.get("client_id", ""))
    if client is None or q.get("redirect_uri") not in client.get("redirect_uris", []):
        return _error("invalid_request", "Unknown client or redirect URI.")
    user_id = q.get("login_hint", "")
    if (
        q.get("response_type") != "code"
        or q.get("code_challenge_method") != "S256"
        or not q.get("code_challenge")
        or not q.get("resource")
        or user_id not in USERS
    ):
        return _error(
            "invalid_request",
            "Need response_type=code, an S256 code_challenge, a resource and a "
            "login_hint naming a user in identities.json.",
        )
    code = secrets.token_urlsafe(24)
    _codes[code] = {
        "client_id": q["client_id"],
        "redirect_uri": q["redirect_uri"],
        "code_challenge": q["code_challenge"],
        "resource": q["resource"],
        "scope": _granted_scope(q.get("scope"), client["scopes"]),
        "user_id": user_id,
        "expires": time.time() + 60,
    }
    params = {"code": code, "iss": issuer()}
    if q.get("state"):
        params["state"] = q["state"]
    return RedirectResponse(f"{q['redirect_uri']}?{urlencode(params)}", 302)


def _authorization_code(form: Any, client_id: str) -> JSONResponse:
    grant = _codes.pop(form.get("code", ""), None)
    verifier = form.get("code_verifier", "")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    if (
        grant is None
        or grant["expires"] < time.time()
        or grant["client_id"] != client_id
        or grant["redirect_uri"] != form.get("redirect_uri")
        or not secrets.compare_digest(challenge, grant["code_challenge"])
    ):
        return _error("invalid_grant", "Authorization code or PKCE verifier rejected.")
    token = mint_token(
        subject=grant["user_id"],
        audience=grant["resource"],
        scope=grant["scope"],
        client_id=client_id,
        extra=_identity_claims(grant["user_id"]),
    )
    return _token_response(token, grant["scope"])


def _client_credentials(form: Any, client_id: str, client: dict) -> JSONResponse:
    resource = form.get("resource")
    if not resource:
        return _error("invalid_target", "A resource parameter is required.")
    scope = _granted_scope(form.get("scope"), client["scopes"])
    token = mint_token(
        subject=client_id,
        audience=resource,
        scope=scope,
        client_id=client_id,
        extra={"door": client.get("door", "service")},
    )
    return _token_response(token, scope)


def _token_exchange(form: Any, client_id: str, client: dict) -> JSONResponse:
    """RFC 8693: swap a token addressed to this client for one addressed upstream.

    The subject token must have been issued by this provider, be unexpired, and
    carry the audience named in ``IDP_EXCHANGE_SOURCE_AUDIENCE`` (the MCP
    server's own resource identifier). The new token keeps the subject, records
    the exchanging client in ``act``, and can only narrow the scope.
    """
    target = form.get("audience") or form.get("resource")
    if form.get("subject_token_type") != ACCESS_TOKEN_TYPE or not target:
        return _error("invalid_request", "Need an access token and a target audience.")
    try:
        subject = jwt.decode(
            form.get("subject_token", ""),
            _private_key.public_key(),
            algorithms=["RS256"],
            issuer=issuer(),
            audience=os.getenv(
                "IDP_EXCHANGE_SOURCE_AUDIENCE", "http://localhost:8080/mcp"
            ),
        )
    except jwt.PyJWTError:
        return _error("invalid_grant", "Subject token rejected.")
    held = subject.get("scope", "").split()
    scope = " ".join(
        s
        for s in _granted_scope(form.get("scope"), client["scopes"]).split()
        if s in held
    )
    carried = {k: subject[k] for k in ("door", "email", "acr", "amr") if k in subject}
    token = mint_token(
        subject=subject["sub"],
        audience=target,
        scope=scope,
        client_id=client_id,
        extra={**carried, "act": {"sub": client_id}},
    )
    return _token_response(token, scope, issued_token_type=ACCESS_TOKEN_TYPE)


async def token(request: Request) -> JSONResponse:
    form = await request.form()
    authenticated = _authenticate_client(form, request)
    if authenticated is None:
        return _error("invalid_client", "Client authentication failed.", 401)
    client_id, client = authenticated
    grant_type = form.get("grant_type")
    if grant_type not in client["grants"]:
        return _error("unauthorized_client", "Grant not allowed for this client.")
    if grant_type == "authorization_code":
        return _authorization_code(form, client_id)
    if grant_type == "client_credentials":
        return _client_credentials(form, client_id, client)
    return _token_exchange(form, client_id, client)


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "healthy", "service": "mock-idp"})


app = Starlette(
    routes=[
        Route("/.well-known/oauth-authorization-server", metadata),
        Route("/.well-known/openid-configuration", metadata),
        Route("/jwks", jwks),
        Route("/authorize", authorize),
        Route("/token", token, methods=["POST"]),
        Route("/health", health),
    ]
)

"""Mock "agency case status" API.

Stands in for a controlled back-end system. Data is synthetic and loaded from
cases.json. It accepts two kinds of credential:

  - ``X-Api-Key``: one shared service key. The caller sees every case and the
    API cannot tell who is really asking.
  - ``Authorization: Bearer <JWT>``: a token from the identity provider whose
    audience is this API. The API then applies its own rules: a member of the
    public sees their own cases, staff and agents see the programs they have
    prior approval for, and writing needs the ``cases:write`` scope.

This is a test double. Do not deploy it.
"""

from __future__ import annotations

import copy
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import jwt
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

_DATA = json.loads((Path(__file__).parent / "cases.json").read_text())
APPROVALS: dict[str, list[str]] = {
    k: v for k, v in _DATA["approvals"].items() if not k.startswith("_")
}
CASES: list[dict[str, Any]] = copy.deepcopy(_DATA["cases"])

# What the API saw on each request, so tests and demos can show who the back
# end believes the caller was. Never holds credentials.
ACCESS_LOG: list[dict[str, Any]] = []

_jwks_cache: dict[str, Any] = {}


def reset() -> None:
    """Restore the fixture data (used by tests)."""
    CASES[:] = copy.deepcopy(_DATA["cases"])
    ACCESS_LOG.clear()
    _jwks_cache.clear()


def api_key() -> str:
    return os.getenv("CASE_API_KEY", "local-dev-service-key")


def audience() -> str:
    return os.getenv("CASE_API_AUDIENCE", "http://localhost:9100")


def idp_issuer() -> str:
    return os.getenv("IDP_ISSUER", "http://localhost:9000")


async def fetch_jwks() -> dict[str, Any]:
    """Fetch the identity provider's signing keys (tests replace this)."""
    url = os.getenv("IDP_JWKS_URI", f"{idp_issuer()}/jwks")
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()


async def _verify(token: str) -> dict[str, Any] | None:
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        if kid not in _jwks_cache:
            for key in (await fetch_jwks())["keys"]:
                _jwks_cache[key["kid"]] = jwt.PyJWK(key)
        return jwt.decode(
            token,
            _jwks_cache[kid].key,
            algorithms=["RS256"],
            issuer=idp_issuer(),
            audience=audience(),
        )
    except (jwt.PyJWTError, httpx.HTTPError, KeyError):
        return None


async def _caller(request: Request) -> dict[str, Any] | None:
    """Work out who is calling, or None if the credential is not acceptable."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        claims = await _verify(header[7:])
        if claims is None:
            return None
        caller = {
            "subject": claims["sub"],
            "via": claims.get("act", {}).get("sub"),
            "door": claims.get("door"),
            "scopes": claims.get("scope", "").split(),
            "all_access": False,
        }
    elif request.headers.get("x-api-key") == api_key():
        caller = {
            "subject": "shared-service-key",
            "via": None,
            "door": None,
            "scopes": ["cases:read", "cases:write"],
            "all_access": True,
        }
    else:
        return None
    ACCESS_LOG.append(
        {
            "method": request.method,
            "path": request.url.path,
            "subject": caller["subject"],
            "via": caller["via"],
        }
    )
    return caller


def _may_see(caller: dict[str, Any], case: dict[str, Any]) -> bool:
    if caller["all_access"]:
        return True
    if caller["door"] == "public":
        return case["applicant"]["id"] == caller["subject"]
    return case["program"] in APPROVALS.get(caller["subject"], [])


def _unauthorized() -> JSONResponse:
    return JSONResponse(
        {"error": "unauthorized"},
        status_code=401,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _forbidden(scope: str) -> JSONResponse:
    return JSONResponse(
        {"error": "insufficient_scope", "required": scope}, status_code=403
    )


def _summary(case: dict[str, Any]) -> dict[str, Any]:
    keys = ("case_id", "program", "case_type", "status", "last_updated")
    return {k: case[k] for k in keys}


async def list_cases(request: Request) -> JSONResponse:
    caller = await _caller(request)
    if caller is None:
        return _unauthorized()
    if "cases:read" not in caller["scopes"]:
        return _forbidden("cases:read")
    q = request.query_params
    try:
        limit = min(max(int(q.get("limit", "20")), 1), 100)
        offset = max(int(q.get("offset", "0")), 0)
    except ValueError:
        return JSONResponse({"error": "invalid_pagination"}, status_code=400)
    matches = [
        c
        for c in CASES
        if _may_see(caller, c)
        and q.get("status") in (None, c["status"])
        and q.get("program") in (None, c["program"])
    ]
    return JSONResponse(
        {
            "total": len(matches),
            "offset": offset,
            "results": [_summary(c) for c in matches[offset : offset + limit]],
        }
    )


def _find(caller: dict[str, Any], case_id: str) -> dict[str, Any] | None:
    # A case the caller may not see looks the same as one that does not exist.
    for case in CASES:
        if case["case_id"] == case_id and _may_see(caller, case):
            return case
    return None


async def get_case(request: Request) -> JSONResponse:
    caller = await _caller(request)
    if caller is None:
        return _unauthorized()
    if "cases:read" not in caller["scopes"]:
        return _forbidden("cases:read")
    case = _find(caller, request.path_params["case_id"])
    if case is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return JSONResponse(case)


async def add_note(request: Request) -> JSONResponse:
    caller = await _caller(request)
    if caller is None:
        return _unauthorized()
    if "cases:write" not in caller["scopes"]:
        return _forbidden("cases:write")
    case = _find(caller, request.path_params["case_id"])
    if case is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    try:
        text = str((await request.json())["text"]).strip()
    except (ValueError, KeyError, TypeError):
        text = ""
    if not text or len(text) > 2000:
        return JSONResponse({"error": "invalid_note"}, status_code=400)
    note = {
        "note_id": f"N-{len(case['notes']) + 1:03d}",
        "author": caller["subject"],
        "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "text": text,
    }
    case["notes"].append(note)
    return JSONResponse(note, status_code=201)


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "healthy", "service": "mock-case-api"})


app = Starlette(
    routes=[
        Route("/v1/cases", list_cases),
        Route("/v1/cases/{case_id}", get_case),
        Route("/v1/cases/{case_id}/notes", add_note, methods=["POST"]),
        Route("/health", health),
    ]
)

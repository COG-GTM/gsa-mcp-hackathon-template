"""Identity pass-through to the case status API, by token exchange.

The token a client presents to this server was issued for this server. The MCP
specification forbids sending it on to another service. Instead, for each
upstream call the server asks the identity provider to exchange the caller's
token for a second one (RFC 8693) that:

  - is addressed to the case status API and nothing else,
  - keeps the caller as the subject, so the API applies its own access rules
    to the real person or agent,
  - records this server as the actor, so the API can see who relayed the call.

There is no shared service key. If there is no caller, there is no upstream
call.
"""

from __future__ import annotations

import httpx
from fastmcp.server.dependencies import get_access_token

from case_status_server.config import settings

TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:access_token"

# Tests set this to an in-process transport so nothing leaves the machine.
_transport: httpx.AsyncBaseTransport | None = None


class NoCallerIdentityError(RuntimeError):
    """The request has no validated caller, so no upstream call is allowed."""


def caller_token() -> str:
    """The validated token of the current request's caller."""
    access_token = get_access_token()
    if access_token is None:
        raise NoCallerIdentityError("No signed-in caller on this request.")
    return access_token.token


async def upstream_headers() -> dict[str, str]:
    """Exchange the caller's token and return the header for the case API."""
    async with httpx.AsyncClient(
        timeout=10.0, trust_env=False, transport=_transport
    ) as client:
        response = await client.post(
            settings.idp_token_endpoint or f"{settings.idp_issuer}/token",
            auth=(settings.mcp_client_id, settings.mcp_client_secret),
            data={
                "grant_type": TOKEN_EXCHANGE,
                "subject_token": caller_token(),
                "subject_token_type": ACCESS_TOKEN_TYPE,
                "audience": settings.case_api_audience,
            },
        )
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}

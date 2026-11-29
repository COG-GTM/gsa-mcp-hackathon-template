"""Authorization for the HTTP endpoint.

This server is an OAuth 2.1 resource server, as the MCP authorization
specification (revision 2026-07-28) requires:

  - It publishes protected-resource metadata (RFC 9728) that names its own
    resource identifier and the authorization server that issues its tokens.
  - A request without a valid token gets 401 with a WWW-Authenticate header
    that points to that metadata.
  - Every request must carry a token whose signature, issuer, expiry and
    audience check out. The audience must be this server's resource
    identifier, so a token issued for any other service is refused.

The server does not issue tokens and has no login page. Which identity
provider signs the tokens is configuration (IDP_ISSUER, IDP_JWKS_URI).
"""

from __future__ import annotations

from urllib.parse import urlsplit

import httpx2
from fastmcp.server.auth import RemoteAuthProvider
from fastmcp.server.auth.providers.jwt import JWTVerifier

from case_status_server.config import settings

# Least privilege: each tool asks for the one scope it needs and no more.
TOOL_SCOPES = {
    "case_search": "cases:read",
    "case_get_status": "cases:read",
    "case_add_note": "cases:write",
}
SCOPES = sorted(set(TOOL_SCOPES.values()))


def build_auth(jwks_client: httpx2.AsyncClient | None = None) -> RemoteAuthProvider:
    """Build the resource-server configuration from settings.

    jwks_client lets tests fetch the signing keys in process.
    """
    resource = urlsplit(settings.mcp_resource_url)
    verifier = JWTVerifier(
        jwks_uri=settings.idp_jwks_uri or f"{settings.idp_issuer}/jwks",
        issuer=settings.idp_issuer,
        audience=settings.mcp_resource_url,
        algorithm="RS256",
        http_client=jwks_client,
    )
    return RemoteAuthProvider(
        token_verifier=verifier,
        authorization_servers=[settings.idp_issuer],
        base_url=f"{resource.scheme}://{resource.netloc}",
        scopes_supported=SCOPES,
        resource_name="Agency Case Status",
    )

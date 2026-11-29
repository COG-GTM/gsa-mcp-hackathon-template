"""Server configuration loaded from environment variables or a .env file.

Every field can be overridden by an environment variable of the same name
(upper- or lower-case). Copy `.env.example` to `.env` for local development.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """MCP server settings. Override any field via environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Transport ─────────────────────────────────────────────────────────────
    # "stdio"          : local subprocess (Claude Desktop / Claude Code / Zed)
    # "streamable-http": remote HTTP server (containers, cloud deploys)
    #
    # NOTE: app.py also auto-selects HTTP when a platform injects DATABRICKS_APP_PORT
    # or PORT, so you usually do NOT need to set this on a cloud host.
    mcp_transport: str = "stdio"
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8000

    # ── Case status API ───────────────────────────────────────────────────────
    # Origin of the agency case status API (the mock in mocks/case_api locally).
    case_api_base_url: str = "http://localhost:9100/v1/"
    # The audience the case status API expects on its tokens.
    case_api_audience: str = "http://localhost:9100"

    # ── Authorization ─────────────────────────────────────────────────────────
    # This server's resource identifier: the public URL of its /mcp endpoint.
    # Tokens must be issued for exactly this audience.
    mcp_resource_url: str = "http://localhost:8080/mcp"
    # The identity provider that issues tokens for this server. Locally this is
    # the mock in mocks/idp. In an agency it is the authorization server in
    # front of the server (for example GSA's gateway or an agency identity
    # broker), which signs people in with Login.gov or a Personal Identity
    # Verification card and gives agents a service identity.
    idp_issuer: str = "http://localhost:9000"
    # Where to fetch the signing keys. Defaults to <idp_issuer>/jwks.
    idp_jwks_uri: str | None = None

    # This server's own client registration at the identity provider, used
    # only to exchange a caller's token for one addressed to the case API.
    # The default secret is the mock's test value. Set a real one from a
    # secret store in any deployment.
    mcp_client_id: str = "case-status-mcp-server"
    mcp_client_secret: str = "mock-mcp-server-secret"
    # Defaults to <idp_issuer>/token.
    idp_token_endpoint: str | None = None


settings = Settings()

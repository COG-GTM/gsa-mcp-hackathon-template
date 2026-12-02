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
    # "stdio"           — local subprocess (Claude Desktop / Claude Code / Zed)
    # "streamable-http" — remote HTTP server (containers, cloud deploys)
    #
    # NOTE: app.py also auto-selects HTTP when a platform injects DATABRICKS_APP_PORT
    # or PORT, so you usually do NOT need to set this on a cloud host.
    mcp_transport: str = "stdio"

    # ── HTTP server (only used when running over HTTP) ────────────────────────
    # Interface to listen on. Loopback by default, so a local HTTP run is not
    # reachable from other machines. When a platform injects a port and MCP_HOST
    # is not set, the server listens on all interfaces (see transport.py).
    mcp_host: str = "127.0.0.1"
    mcp_port: int = 8000

    # Comma-separated Host header values to accept besides localhost, for
    # example "datagov-catalog-mcp.apps.internal". Other hosts get HTTP 421.
    mcp_allowed_hosts: str = ""
    # Comma-separated browser origins to accept, for example
    # "https://chat.example.gov". A request whose Origin header is neither
    # listed here nor the server's own origin gets HTTP 403.
    mcp_allowed_origins: str = ""


settings = Settings()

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
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8000

    # Transport security (HTTP only)
    # Hostnames this server answers to, comma separated, for example
    # "scorecard-mcp-server.app.cloud.gov". localhost is always allowed. A
    # request for any other Host is refused with 421 Misdirected Request.
    mcp_allowed_hosts: str = ""
    # Browser origins allowed to call the server, comma separated, for example
    # "https://agent.example.gov". A request from a page on any other origin
    # is refused with 403. Requests with no Origin header (every client that is
    # not a browser) are not affected.
    mcp_allowed_origins: str = ""

    # ── Dataset API keys ──────────────────────────────────────────────────────
    # College Scorecard is served through api.data.gov, which needs a key.
    # Sign up at https://api.data.gov/signup/ and set DATA_GOV_API_KEY.
    data_gov_api_key: str = "DEMO_KEY"

    log_level: str = "INFO"

    @staticmethod
    def _split(value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    @property
    def allowed_hosts(self) -> list[str]:
        return self._split(self.mcp_allowed_hosts)

    @property
    def allowed_origins(self) -> list[str]:
        # The platform router ends TLS and passes plain HTTP to the server, so
        # the server cannot tell that a page served from its own hostname is
        # same-origin. List the HTTPS origin of each allowed hostname.
        own = [f"https://{host}" for host in self.allowed_hosts]
        return own + self._split(self.mcp_allowed_origins)


settings = Settings()

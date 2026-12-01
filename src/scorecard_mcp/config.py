"""Server configuration loaded from environment variables or a .env file.

Every field can be overridden by an environment variable of the same name
(upper- or lower-case). Copy `.env.example` to `.env` for local development.
"""

from __future__ import annotations

import ipaddress
import re

from pydantic_settings import BaseSettings, SettingsConfigDict


def _without_ipv6_brackets(item: str) -> str:
    def literal(match: re.Match) -> str:
        try:
            ipaddress.IPv6Address(match.group(1))
        except ValueError:
            return match.group(0)
        return match.group(1)

    return re.sub(r"\[([^\]]*)\]", literal, item)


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
    def _split(value: str, ipv6_brackets: bool = False) -> list[str]:
        items = [item.strip() for item in value.split(",") if item.strip()]
        for item in items:
            # FastMCP matches entries as glob patterns. A pattern such as "*"
            # would switch the check off, so only exact names are accepted.
            # Brackets around an IPv6 host, as in "[2001:db8::1]", are not a
            # pattern: FastMCP strips them from hosts before matching. It
            # does not strip them from origins.
            checked = _without_ipv6_brackets(item) if ipv6_brackets else item
            if any(char in checked for char in "*?["):
                raise ValueError(
                    f"{item!r}: wildcards are not allowed in MCP_ALLOWED_HOSTS "
                    "or MCP_ALLOWED_ORIGINS. List each name exactly."
                )
        return items

    @property
    def allowed_hosts(self) -> list[str]:
        return self._split(self.mcp_allowed_hosts, ipv6_brackets=True)

    @property
    def allowed_origins(self) -> list[str]:
        # The platform router ends TLS and passes plain HTTP to the server, so
        # the server cannot tell that a page served from its own hostname is
        # same-origin. List the HTTPS origin of each allowed hostname.
        own = [f"https://{host}" for host in self.allowed_hosts]
        return own + self._split(self.mcp_allowed_origins)


settings = Settings()

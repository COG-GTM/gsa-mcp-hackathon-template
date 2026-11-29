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

    # ── Dataset API keys ──────────────────────────────────────────────────────
    # College Scorecard is served through api.data.gov, which needs a key.
    # Sign up at https://api.data.gov/signup/ and set DATA_GOV_API_KEY, or
    # point DATA_GOV_API_KEY_FILE at a file the platform's secret store mounts.
    # There is no default: a missing key is an error, not a silent DEMO_KEY.
    data_gov_api_key: str = ""
    data_gov_api_key_file: str = ""

    log_level: str = "INFO"


settings = Settings()

"""Server configuration loaded from environment variables or a .env file.

Every field can be overridden by an environment variable of the same name
(upper- or lower-case). Copy `.env.example` to `.env` for local development.
"""

from __future__ import annotations

from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(RuntimeError):
    """A required setting is missing, so the server must not start."""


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
    # Service key the server uses for every call to the case status API.
    # Required, with no default: a deployment that sets no key must not start.
    case_api_key: str

    @field_validator("case_api_key")
    @classmethod
    def _key_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value


def load_settings() -> Settings:
    """Build the settings, refusing to start without the upstream service key."""
    try:
        return Settings()
    except ValidationError as exc:
        if any(error["loc"] == ("case_api_key",) for error in exc.errors()):
            raise ConfigurationError(
                "CASE_API_KEY is not set. Set it to the service key for the case "
                "status API (environment variable or .env file). The server has "
                "no default key and will not start without one."
            ) from None
        raise


settings = load_settings()

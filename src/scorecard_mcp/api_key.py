"""The api.data.gov key: where it comes from and how it stays out of logs."""

from __future__ import annotations

import logging
from pathlib import Path

from scorecard_mcp.config import Settings

REDACTED = "[REDACTED]"


class ApiKeyError(RuntimeError):
    """The server has no usable API key. Safe to show to an MCP client."""


def current_api_key() -> str:
    """Read the key on every call, so a rotated key is used without a restart.

    DATA_GOV_API_KEY_FILE (a file mounted by the secret store) wins over
    DATA_GOV_API_KEY (environment or .env).
    """
    try:
        fresh = Settings()
    except ValueError:
        raise ApiKeyError(
            "The server's configuration is invalid. "
            "This is a server configuration problem; retrying will not help."
        ) from None
    key = fresh.data_gov_api_key
    if fresh.data_gov_api_key_file:
        try:
            key = Path(fresh.data_gov_api_key_file).read_text().strip()
        except (OSError, UnicodeDecodeError):
            raise ApiKeyError(
                "The server could not read its API key file. "
                "This is a server configuration problem; retrying will not help."
            ) from None
    if not key:
        raise ApiKeyError(
            "The server has no api.data.gov key configured. "
            "This is a server configuration problem; retrying will not help."
        )
    return key


class RedactKeyFilter(logging.Filter):
    """Replace the current key with a marker in every log record.

    The key is sent in a header and never formatted into a message, so this
    filter should have nothing to do. It is here in case a library logs
    request headers.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            key = current_api_key()
        except ApiKeyError:
            return True
        message = record.getMessage()
        if key in message:
            record.msg = message.replace(key, REDACTED)
            record.args = None
        return True


def install_log_redaction() -> None:
    for handler in logging.getLogger().handlers:
        handler.addFilter(RedactKeyFilter())

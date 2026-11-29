"""Structured logging with an explicit field allowlist.

A field that is not on the list is not logged. Search text, URLs, query
strings, headers and response bodies are deliberately not on the list.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger("scorecard_mcp")

ALLOWED_LOG_FIELDS = frozenset(
    {
        "tool",
        "path",
        "status",
        "duration_ms",
        "result_count",
        "state",
        "page",
        "per_page",
        "school_id",
        "error_type",
    }
)


def log_event(event: str, **fields: Any) -> None:
    """Write one JSON log line holding only allowlisted fields."""
    record: dict[str, Any] = {"event": event}
    record.update({k: v for k, v in fields.items() if k in ALLOWED_LOG_FIELDS})
    dropped = sorted(set(fields) - ALLOWED_LOG_FIELDS)
    if dropped:
        record["dropped_fields"] = dropped  # names only, never values
    logger.info(json.dumps(record))


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level, format="%(message)s")
    # httpx logs every request URL, query string included, at INFO, and
    # httpcore logs raw headers at DEBUG.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

"""Audit record for every tool call.

One JSON line per call, written to the "case_status.audit" logger. The record
is built from an allowlist: a field that is not named in AUDIT_FIELDS cannot
be written. Arguments are recorded as a SHA-256 hash, so the log shows that
two calls were the same without holding note text or search terms. Tool
results, applicant details and tokens are never logged.

The fields follow the minimum logging baseline in Office of Management and
Budget memorandum M-26-14 (May 22, 2026): who acted, on what, when, and with
what result. See the README for what this server covers and what the log
platform has to cover.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from fastmcp.exceptions import NotFoundError
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware import Middleware, MiddlewareContext

from case_status_server.auth import TOOL_SCOPES

CASE_ID_PATTERN = re.compile(r"CS-\d{4}-\d{6}")

audit_log = logging.getLogger("case_status.audit")
audit_log.setLevel(logging.INFO)
# Standard error, one JSON object per line, for the platform's log shipper.
# Standard output is reserved for the protocol when running over stdio.
_handler = logging.StreamHandler()
_handler.setFormatter(logging.Formatter("%(message)s"))
audit_log.addHandler(_handler)

AUDIT_FIELDS = (
    "time",  # UTC, ISO 8601
    "user",  # subject of the caller's token: the person or agent
    "agent",  # client application that presented the token
    "tool",  # tool that was called
    "arguments_sha256",  # hash of the arguments, not the arguments
    "target",  # case number acted on, or "cases" for a search
    "outcome",  # "ok", "error" or "denied"
)


def arguments_hash(arguments: dict[str, Any] | None) -> str:
    canonical = json.dumps(arguments or {}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def write_audit_record(**values: Any) -> None:
    """Write one record holding exactly the allowlisted fields."""
    record = {field: values.get(field) for field in AUDIT_FIELDS}
    audit_log.info(json.dumps(record))


def _target(arguments: dict[str, Any]) -> str:
    """The case number if it is one; never free text a caller typed there."""
    if "case_id" not in arguments:
        return "cases"
    case_id = str(arguments["case_id"])
    return case_id if CASE_ID_PATTERN.fullmatch(case_id) else "invalid"


class AuditMiddleware(Middleware):
    """Record every tool call, whether it succeeded, failed or was refused."""

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        token = get_access_token()
        arguments = context.message.arguments or {}
        known = context.message.name in TOOL_SCOPES
        outcome = "error"
        try:
            result = await call_next(context)
            failed = "error" in (result.structured_content or {})
            outcome = "error" if failed else "ok"
            return result
        except NotFoundError:
            # A tool the caller's scopes do not allow is hidden from them.
            outcome = "denied" if known else "error"
            raise
        finally:
            write_audit_record(
                time=datetime.now(UTC).isoformat(timespec="seconds"),
                user=token.claims.get("sub") if token else None,
                agent=token.client_id if token else None,
                tool=context.message.name if known else "unknown",
                arguments_sha256=arguments_hash(arguments),
                target=_target(arguments),
                outcome=outcome,
            )

"""Shared helpers: HTTP client, response formatting, and pagination.

Import these from your tool modules instead of re-implementing them. Keeping
I/O and formatting here keeps each tool file focused on its own logic.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx

from scorecard_mcp.api_key import current_api_key
from scorecard_mcp.quota import quota

logger = logging.getLogger("scorecard_mcp")

# Federal APIs can be slow or intermittently unresponsive — always use an
# explicit timeout. Bump this for large exports.
DEFAULT_TIMEOUT = 30.0
MAX_RESPONSE_BYTES = 5_000_000
MAX_ERROR_BYTES = 4_096

# Keep outbound origins operator-controlled. Do not replace this with a tool
# argument; add another narrowly scoped client when integrating another API.
API_BASE_URL = "https://api.data.gov/ed/collegescorecard/v1/"


# Error codes api.data.gov returns with status 403 when it rejects the key.
KEY_REJECTED_CODES = {
    "API_KEY_MISSING",
    "API_KEY_INVALID",
    "API_KEY_DISABLED",
    "API_KEY_UNAUTHORIZED",
    "API_KEY_UNVERIFIED",
}


class UpstreamServiceError(RuntimeError):
    """Sanitized external-service failure safe to return to an MCP client."""


class _KeyRejected(Exception):
    def __init__(self, code: str) -> None:
        self.code = code


def _rate_limited_error(key: str) -> UpstreamServiceError:
    minutes = max(1, round(quota.seconds_blocked(key) / 60))
    return UpstreamServiceError(
        "The api.data.gov rate limit for this server is used up. The limit is "
        "shared by every user of this server. Do not retry now; try again in "
        f"about {minutes} minutes."
    )


async def _key_rejection_code(response: httpx.Response) -> str | None:
    """Return the api.data.gov error code if a 403 is about the API key."""
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body.extend(chunk)
        if len(body) > MAX_ERROR_BYTES:
            return None
    try:
        code = json.loads(body)["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return None
    return code if isinstance(code, str) and code in KEY_REJECTED_CODES else None


def _validate_relative_path(path: str) -> str:
    """Reject paths that could select or escape the configured API origin."""
    parsed = urlsplit(path)
    decoded_path = parsed.path
    for _ in range(3):
        decoded = unquote(decoded_path)
        if decoded == decoded_path:
            break
        decoded_path = decoded
    segments = decoded_path.replace("\\", "/").split("/")
    if (
        not path
        or parsed.scheme
        or parsed.netloc
        or parsed.query
        or parsed.fragment
        or decoded_path.startswith(("/", "\\"))
        or any(segment in {".", ".."} for segment in segments)
    ):
        raise ValueError("path must be a relative API path without a query or fragment")
    return path


async def fetch_json(
    path: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> Any:
    """GET a path from the fixed API origin and return parsed JSON.

    If api.data.gov rejects the key, the key is read again. If it has been
    rotated, the request is retried once with the new key.

    Raises:
        ValueError: if path could select or escape the configured API origin.
        ApiKeyError: if the server has no key configured.
        UpstreamServiceError: with a sanitized message for external failures.
    """
    safe_path = _validate_relative_path(path)
    key = current_api_key()
    if quota.seconds_blocked(key):
        raise _rate_limited_error(key)

    try:
        return await _get_json(safe_path, params, headers, timeout, key)
    except _KeyRejected as rejected:
        code = rejected.code
        new_key = current_api_key()
        if new_key != key:
            if quota.seconds_blocked(new_key):
                raise _rate_limited_error(new_key) from None
            logger.warning("api key rejected code=%s, retrying with new key", code)
            try:
                return await _get_json(safe_path, params, headers, timeout, new_key)
            except _KeyRejected as again:
                code = again.code
        raise UpstreamServiceError(
            f"api.data.gov rejected this server's API key ({code}). "
            "The server operator has to replace the key; retrying will not help."
        ) from None


async def _get_json(
    safe_path: str,
    params: dict[str, Any] | None,
    headers: dict[str, str] | None,
    timeout: float,
    key: str,
) -> Any:
    try:
        async with httpx.AsyncClient(
            base_url=API_BASE_URL,
            follow_redirects=False,
            timeout=timeout,
            trust_env=False,
        ) as client:
            # The key goes in a header, never in the URL, so it cannot end up
            # in a logged URL, an exception message or a proxy access log.
            async with client.stream(
                "GET",
                safe_path,
                params=params,
                headers={**(headers or {}), "X-Api-Key": key},
            ) as response:
                quota.update(response.headers)
                logger.info(
                    "scorecard request path=%s status=%s ratelimit_remaining=%s",
                    safe_path,
                    response.status_code,
                    quota.remaining,
                )
                if response.status_code == 429:
                    quota.block(response.headers, key)
                    raise _rate_limited_error(key)
                if response.status_code == 403:
                    code = await _key_rejection_code(response)
                    if code:
                        raise _KeyRejected(code)
                response.raise_for_status()
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > MAX_RESPONSE_BYTES:
                        raise UpstreamServiceError(
                            "Upstream response exceeded the size limit."
                        )
                return json.loads(content)
    except UpstreamServiceError:
        raise
    except httpx.HTTPStatusError as exc:
        raise UpstreamServiceError(
            f"Upstream service returned status {exc.response.status_code}."
        ) from None
    except (httpx.DecodingError, json.JSONDecodeError, UnicodeDecodeError):
        raise UpstreamServiceError("Upstream service returned invalid JSON.") from None
    except httpx.RequestError:
        raise UpstreamServiceError("Upstream service request failed.") from None


def paginate(items: list[Any], limit: int, offset: int) -> dict[str, Any]:
    """Slice a list and return a standard pagination envelope.

    Returns a dict with `total`, `count`, `offset`, `items`, `has_more`, and
    `next_offset` — the shape recommended in the MCP best-practices guide.
    """
    total = len(items)
    window = items[offset : offset + limit]
    next_offset = offset + len(window)
    return {
        "total": total,
        "count": len(window),
        "offset": offset,
        "items": window,
        "has_more": next_offset < total,
        "next_offset": next_offset if next_offset < total else None,
    }

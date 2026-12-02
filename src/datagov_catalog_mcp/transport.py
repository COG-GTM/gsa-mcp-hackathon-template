"""HTTP transport settings: endpoint path, stateless mode, bind host, and the
Host / Origin allow-list.

These are set here, in the repository, so they do not depend on framework
defaults. `app.py` passes `http_options()` to `mcp.run()`.
"""

from __future__ import annotations

import json
import logging
import os
from fnmatch import fnmatchcase
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlsplit

import fastmcp
from fastmcp.server.http import HostOriginGuardMiddleware
from starlette.datastructures import Headers
from starlette.middleware import Middleware
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from datagov_catalog_mcp.config import Settings, settings

logger = logging.getLogger(__name__)

# The one path that speaks MCP over Streamable HTTP.
MCP_PATH = "/mcp"

# No session is kept in a replica's memory: each request gets a new transport,
# so any replica can answer any request.
STATELESS_HTTP = True

LOOPBACK_HOST = "127.0.0.1"
ALL_INTERFACES = "0.0.0.0"
UNSPECIFIED = frozenset({"", "0.0.0.0", "::"})

# Platform health probes call the container directly, with a Host header the
# allow-list cannot know in advance. /health returns a fixed body.
UNGUARDED_PATHS = frozenset({"/health"})


def _is_loopback(host: str | None) -> bool:
    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


DEFAULT_PORTS = {"http": 80, "https": 443}


def _origin_parts(
    value: str, scheme: str = "http"
) -> tuple[str, str, int | None] | None:
    """`(scheme, host, port)` of an Origin, or of a Host header given its scheme.

    The scheme's default port is filled in, so `http://localhost` and
    `http://localhost:80` compare equal.
    """
    try:
        parsed = urlsplit(value.strip() if "://" in value else f"{scheme}://{value}")
        port = parsed.port
    except ValueError:
        return None
    if not parsed.hostname:
        return None
    scheme = parsed.scheme.lower()
    return scheme, parsed.hostname.lower(), port or DEFAULT_PORTS.get(scheme)


class HostOriginGuard:
    """Reject requests whose Host or Origin header is not on the allow-list.

    A Host that is not allowed gets HTTP 421. An Origin that is not allowed gets
    HTTP 403. Requests with no Origin header (non-browser MCP clients) pass the
    Origin check. Paths in `UNGUARDED_PATHS` skip both checks.

    FastMCP's guard lets any loopback Origin reach a loopback Host, whatever
    the port. This one does not: another web app on the same machine is a
    different origin and must be listed like any other.
    """

    def __init__(
        self,
        app: ASGIApp,
        allowed_hosts: list[str],
        allowed_origins: list[str],
    ) -> None:
        self.app = app
        self.allowed_origins = [o.strip().rstrip("/").lower() for o in allowed_origins]
        self.guard = HostOriginGuardMiddleware(
            app,
            allowed_hosts=allowed_hosts,
            allowed_origins=allowed_origins,
            mode="strict",
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] in UNGUARDED_PATHS:
            await self.app(scope, receive, send)
            return
        if scope["type"] == "http" and self._foreign_loopback_origin(scope):
            await Response("Forbidden Origin", status_code=403)(scope, receive, send)
            return
        await self.guard(scope, receive, send)

    def _foreign_loopback_origin(self, scope: Scope) -> bool:
        headers = Headers(scope=scope)
        raw = headers.get("origin")
        origin = _origin_parts(raw) if raw else None
        host = _origin_parts(headers.get("host", ""), scope.get("scheme", "http"))
        if not (origin and host):
            return False
        if not (_is_loopback(origin[1]) and _is_loopback(host[1])):
            return False
        if origin[1:] == host[1:]:
            return False
        return not self._origin_listed(raw, origin)

    def _origin_listed(self, raw: str, origin: tuple[str, str, int | None]) -> bool:
        for entry in self.allowed_origins:
            if entry == "*" or _origin_parts(entry) == origin:
                return True
            # Glob entries such as `http://localhost:*`. Entries with `[` are
            # IPv6 literals, not character classes, and only match exactly.
            if "*" in entry and "[" not in entry and fnmatchcase(raw.lower(), entry):
                return True
        return False


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _cloud_foundry_hosts() -> list[str]:
    """Hostnames of the routes Cloud Foundry mapped to this app, if any."""
    raw = os.getenv("VCAP_APPLICATION")
    if not raw:
        return []
    try:
        uris = json.loads(raw).get("application_uris") or []
    except (ValueError, AttributeError):
        return []
    return [uri.split("/", 1)[0] for uri in uris if isinstance(uri, str) and uri]


def bind_host(platform: bool, config: Settings | None = None) -> str:
    """Pick the interface to listen on.

    Local runs listen on loopback only. On a hosting platform the router reaches
    the container over its network interface, so the server listens on all
    interfaces there. An explicit `MCP_HOST` wins in both cases.
    """
    config = config or settings
    if "mcp_host" in config.model_fields_set:
        return config.mcp_host
    return ALL_INTERFACES if platform else LOOPBACK_HOST


def allowed_hosts(platform: bool, config: Settings | None = None) -> list[str]:
    """Host header values to accept, on top of loopback and the bind address.

    FastMCP's own `FASTMCP_HTTP_ALLOWED_HOSTS` setting is honored too.
    """
    config = config or settings
    hosts = [
        *_split(config.mcp_allowed_hosts),
        *(fastmcp.settings.http_allowed_hosts or []),
    ]
    # Mapped routes are trusted only when the operator listed no hosts: a
    # public route left over from an earlier push must not be allowed silently.
    if not hosts:
        hosts = _cloud_foundry_hosts()
    # A name the operator chose to listen on is a name clients will use.
    if "mcp_host" in config.model_fields_set and config.mcp_host not in UNSPECIFIED:
        hosts.append(config.mcp_host)
    if hosts or not platform:
        return hosts
    # FASTMCP_HTTP_HOST_ORIGIN_PROTECTION=true asks for strict checks: keep
    # them rather than falling back to any Host.
    if fastmcp.settings.http_host_origin_protection is True:
        return hosts
    logger.warning(
        "MCP_ALLOWED_HOSTS is not set: accepting any Host header. "
        "Set it to the hostname clients use to reach this server."
    )
    return ["*"]


def allowed_origins(config: Settings | None = None) -> list[str]:
    """Browser origins to accept, on top of the server's own origin.

    FastMCP's own `FASTMCP_HTTP_ALLOWED_ORIGINS` setting is honored too.
    """
    config = config or settings
    return [
        *_split(config.mcp_allowed_origins),
        *(fastmcp.settings.http_allowed_origins or []),
    ]


def http_options(platform: bool, config: Settings | None = None) -> dict[str, Any]:
    """Keyword arguments for `mcp.run()` / `mcp.http_app()` in HTTP mode."""
    return {
        "transport": "http",
        "path": MCP_PATH,
        "stateless_http": STATELESS_HTTP,
        # FastMCP's built-in guard is replaced by HostOriginGuard below, which
        # uses the same checks in strict mode and exempts the health probe.
        "host_origin_protection": False,
        "middleware": [
            Middleware(
                HostOriginGuard,
                allowed_hosts=allowed_hosts(platform, config),
                allowed_origins=allowed_origins(config),
            )
        ],
    }

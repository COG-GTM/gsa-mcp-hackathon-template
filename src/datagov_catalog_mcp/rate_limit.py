"""Limit how fast clients can call tools.

Every tool call becomes a request to Data.gov, so an agent in a loop could
flood a shared public service. A token bucket allows short bursts and holds
the sustained rate down. The bucket lives in this process, so the limit
applies per running copy of the server.
"""

from __future__ import annotations

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.server.middleware.rate_limiting import TokenBucketRateLimiter


class ToolRateLimit(Middleware):
    def __init__(self, calls_per_second: float, burst: int) -> None:
        self._bucket = TokenBucketRateLimiter(burst, calls_per_second)

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        if not await self._bucket.consume():
            raise ToolError(
                "Rate limit reached for this server. Wait a few seconds, then "
                "retry the same call."
            )
        return await call_next(context)

    def refill(self) -> None:
        self._bucket.tokens = self._bucket.capacity

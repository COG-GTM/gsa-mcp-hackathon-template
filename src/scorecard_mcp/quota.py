"""Track the api.data.gov rate limit this server shares across all its users.

api.data.gov counts requests per API key (1,000 per hour by default, on a
rolling window, across every api.data.gov service the key calls). Every
response carries X-RateLimit-Limit and X-RateLimit-Remaining. Those headers
are the shared counter: they already include requests made by other replicas
of this server, so nothing here needs to be synchronized between replicas.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

LOW_QUOTA_FRACTION = 0.1
DEFAULT_BLOCK_SECONDS = 3600  # the hourly window, when no Retry-After is sent


class Quota:
    def __init__(self) -> None:
        self.limit: int | None = None
        self.remaining: int | None = None
        self.blocked_until: float = 0.0
        self.blocked_key: str | None = None

    def update(self, headers: Mapping[str, str]) -> None:
        """Record the counters from any api.data.gov response."""
        limit = headers.get("x-ratelimit-limit", "")
        remaining = headers.get("x-ratelimit-remaining", "")
        if limit.isdigit() and remaining.isdigit():
            self.limit, self.remaining = int(limit), int(remaining)

    def block(self, headers: Mapping[str, str], key: str) -> None:
        """api.data.gov answered 429: stop calling it until the block lifts.

        The block belongs to the key that was limited. A rotated key starts
        with its own quota.
        """
        retry_after = headers.get("retry-after", "")
        seconds = int(retry_after) if retry_after.isdigit() else DEFAULT_BLOCK_SECONDS
        self.blocked_until = time.monotonic() + seconds
        self.blocked_key = key

    def seconds_blocked(self, key: str) -> int:
        if key != self.blocked_key:
            return 0
        return max(0, round(self.blocked_until - time.monotonic()))

    def is_low(self) -> bool:
        if not self.limit or self.remaining is None:
            return False
        return self.remaining <= self.limit * LOW_QUOTA_FRACTION

    def annotate(self, result: dict[str, Any]) -> dict[str, Any]:
        """Tell the model when the shared quota is nearly gone."""
        if self.is_low():
            result["quota_warning"] = (
                f"{self.remaining} of {self.limit} api.data.gov requests are "
                "left this hour, shared by every user of this server. "
                "Make only the calls you need."
            )
        return result


quota = Quota()

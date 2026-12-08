"""Rate limit on login link requests per email address, with the `limits` library.

The counters live in `limits`' in-memory storage, created at app start-up and kept in
`app.state`. With several server processes the storage would become Redis (configuration only).
"""

import math
import time

from limits import RateLimitItemPerMinute
from limits.aio.storage import MemoryStorage
from limits.aio.strategies import MovingWindowRateLimiter

from app.errors import ApiError


class LoginLinkLimiter:
    def __init__(self, per_email: int) -> None:
        self._limiter = MovingWindowRateLimiter(MemoryStorage())
        self._per_email = RateLimitItemPerMinute(per_email, 15)

    async def hit(self, *, email: str) -> None:
        """Counts one request for the address; raises `429 rate_limited` above the limit."""
        if await self._limiter.hit(self._per_email, "login-link", "email", email):
            return
        stats = await self._limiter.get_window_stats(self._per_email, "login-link", "email", email)
        retry_after = max(1, math.ceil(stats.reset_time - time.time()))
        raise ApiError(
            429, "rate_limited", "Too many login link requests for this email",
            {"retry_after_seconds": retry_after}, headers={"Retry-After": str(retry_after)},
        )

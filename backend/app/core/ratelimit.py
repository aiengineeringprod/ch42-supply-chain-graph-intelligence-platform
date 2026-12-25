"""Rate-limit stores. Default: in-process sliding window (per replica). FEATURE_SHARED_RATE_LIMIT: Redis fixed window
shared by all replicas. Keys are hashed before storage so no token fragment is written to Redis."""
from __future__ import annotations

import hashlib
import time
from collections import defaultdict, deque
from typing import Protocol

from app.core.logging import get_logger

log = get_logger("scgip.ratelimit")
WINDOW_SECONDS = 60


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]


class RateLimitStore(Protocol):
    async def allow(self, key: str, per_minute: int) -> bool: ...


class InProcessLimiter:
    """Sliding window held in memory. Not shared across replicas."""

    def __init__(self, clock=time.monotonic):
        self.hits: dict[str, deque] = defaultdict(deque)
        self._clock = clock

    async def allow(self, key: str, per_minute: int) -> bool:
        now = self._clock()
        window = self.hits[_digest(key)]
        while window and now - window[0] > WINDOW_SECONDS:
            window.popleft()
        if len(window) >= per_minute:
            return False
        window.append(now)
        return True


class RedisLimiter:
    """Fixed window per minute using INCR and EXPIRE. `client` is a redis.asyncio client (or a test double).

    Fails open when the store is unreachable: the request is allowed and a warning is logged, so a Redis outage
    does not become an API outage. This is a documented trade-off (see docs/feature-flags.md).
    """

    def __init__(self, client, prefix: str = "scgip:rl", clock=time.time):
        self.client = client
        self.prefix = prefix
        self._clock = clock

    async def allow(self, key: str, per_minute: int) -> bool:
        bucket = int(self._clock() // WINDOW_SECONDS)
        bucket_key = f"{self.prefix}:{_digest(key)}:{bucket}"
        try:
            count = await self.client.incr(bucket_key)
            if count == 1:
                await self.client.expire(bucket_key, WINDOW_SECONDS * 2)
        except Exception as exc:  # noqa: BLE001 - store outage must not take the API down
            log.warning("shared rate limit store unavailable; failing open",
                        extra={"extra_fields": {"reason": type(exc).__name__}})
            return True
        return int(count) <= per_minute

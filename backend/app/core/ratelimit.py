"""Fixed-window rate limiting.

Redis in every shared environment. The in-memory backend exists for local
development and tests only; settings validation refuses it outside development.
"""

from __future__ import annotations

import time
from typing import Protocol

from app.core.config import get_settings


class RateLimiter(Protocol):
    async def hit(self, key: str, window_seconds: int) -> int:
        """Record one event and return the count in the current window."""

    async def count(self, key: str, window_seconds: int) -> int: ...

    async def reset(self, key: str) -> None: ...


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._data: dict[str, tuple[int, float]] = {}

    def _current(self, key: str, window: int) -> tuple[int, float]:
        n, start = self._data.get(key, (0, time.monotonic()))
        if time.monotonic() - start >= window:
            n, start = 0, time.monotonic()
        return n, start

    async def hit(self, key: str, window_seconds: int) -> int:
        n, start = self._current(key, window_seconds)
        self._data[key] = (n + 1, start)
        return n + 1

    async def count(self, key: str, window_seconds: int) -> int:
        return self._current(key, window_seconds)[0]

    async def reset(self, key: str) -> None:
        self._data.pop(key, None)

    def clear(self) -> None:
        self._data.clear()


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(url)

    async def hit(self, key: str, window_seconds: int) -> int:
        k = f"rl:{key}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(k)
            pipe.expire(k, window_seconds, nx=True)
            n, _ = await pipe.execute()
        return int(n)

    async def count(self, key: str, window_seconds: int) -> int:
        v = await self._redis.get(f"rl:{key}")
        return int(v or 0)

    async def reset(self, key: str) -> None:
        await self._redis.delete(f"rl:{key}")


_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        s = get_settings()
        if s.rate_limit_backend == "memory":
            _limiter = MemoryRateLimiter()
        else:
            _limiter = RedisRateLimiter(s.redis_url.get_secret_value())
    return _limiter


def set_rate_limiter(limiter: RateLimiter) -> None:
    global _limiter
    _limiter = limiter

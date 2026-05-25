"""Redis-backed token bucket rate limiter."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis

from src.core.config import get_settings

_LUA_TOKEN_BUCKET = """
local key      = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill   = tonumber(ARGV[2])  -- tokens per second
local now      = tonumber(ARGV[3])
local cost     = tonumber(ARGV[4])

local data    = redis.call('HMGET', key, 'tokens', 'updated')
local tokens  = tonumber(data[1])
local updated = tonumber(data[2])

if tokens == nil then
    tokens  = capacity
    updated = now
end

local elapsed = math.max(0, now - updated)
tokens = math.min(capacity, tokens + elapsed * refill)

local allowed = 0
if tokens >= cost then
    tokens  = tokens - cost
    allowed = 1
end

redis.call('HMSET', key, 'tokens', tokens, 'updated', now)
redis.call('EXPIRE', key, 120)

local reset_in = 0
if tokens < capacity then
    reset_in = (capacity - tokens) / refill
end

return {allowed, tokens, reset_in}
"""


@dataclass(frozen=True)
class RateLimitResult:
    """Outcome of a single :meth:`RateLimiter.check` call."""

    allowed: bool
    remaining: int
    reset_at: float


def retry_after_seconds(rate_result: Any) -> int:
    reset_at = getattr(rate_result, "reset_at", None)
    if reset_at is None:
        return 1
    return max(1, math.ceil(float(reset_at) - time.time()))


def rate_limit_retry_message(rate_result: Any) -> str:
    seconds = retry_after_seconds(rate_result)
    return f"Rate limit exceeded. Please try again in {seconds} seconds."


class RateLimiter:
    """Distributed token-bucket limiter keyed by user id."""

    def __init__(
        self,
        redis: Redis,
        capacity: int | None = None,
        window_seconds: int = 60,
        key_prefix: str = "rate:chat",
    ) -> None:
        settings = get_settings()
        self._redis = redis
        self._capacity = capacity or settings.rate_limit_per_minute
        self._window = window_seconds
        self._refill = self._capacity / float(window_seconds)
        self._key_prefix = key_prefix
        self._script = self._redis.register_script(_LUA_TOKEN_BUCKET)

    def _key(self, user_id: str) -> str:
        return f"{self._key_prefix}:{user_id}"

    async def check(self, user_id: str, cost: int = 1) -> RateLimitResult:
        """Consume ``cost`` tokens for ``user_id`` and return the result."""
        if not user_id:
            raise ValueError("user_id must be a non-empty string")
        if cost <= 0:
            raise ValueError("cost must be a positive integer")

        now = time.time()
        result = await self._script(
            keys=[self._key(user_id)],
            args=[self._capacity, self._refill, now, cost],
        )
        allowed_raw, tokens_raw, reset_in_raw = result
        allowed = bool(int(allowed_raw))
        remaining = int(float(tokens_raw))
        reset_at = now + float(reset_in_raw)
        return RateLimitResult(
            allowed=allowed,
            remaining=remaining,
            reset_at=reset_at,
        )

    async def reset(self, user_id: str) -> None:
        """Drop the bucket for ``user_id``."""
        await self._redis.delete(self._key(user_id))

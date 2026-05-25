"""Unit tests for :mod:`src.core.rate_limiter`."""
from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.rate_limiter import RateLimiter


class _FakeScript:
    """Mimic ``redis.commands.core.Script`` against an in-memory bucket."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.tokens: float = float(capacity)
        self.updated: float | None = None

    async def __call__(self, keys: list[str], args: list[Any]) -> list[Any]:
        capacity = float(args[0])
        refill = float(args[1])
        now = float(args[2])
        cost = float(args[3])

        if self.updated is None:
            self.updated = now
            self.tokens = capacity

        elapsed = max(0.0, now - self.updated)
        self.tokens = min(capacity, self.tokens + elapsed * refill)
        self.updated = now

        allowed = 1 if self.tokens >= cost else 0
        if allowed:
            self.tokens -= cost
        reset_in = 0.0 if self.tokens >= capacity else (capacity - self.tokens) / refill
        return [allowed, self.tokens, reset_in]


@pytest.fixture
def fake_redis() -> MagicMock:
    redis = MagicMock()
    redis.delete = AsyncMock(return_value=1)
    return redis


@pytest.fixture
def limiter(fake_redis: MagicMock) -> RateLimiter:
    fake_script = _FakeScript(capacity=3)
    fake_redis.register_script = MagicMock(return_value=fake_script)
    return RateLimiter(redis=fake_redis, capacity=3, window_seconds=60)


@pytest.mark.asyncio
async def test_first_request_allowed(limiter: RateLimiter) -> None:
    result = await limiter.check("user-1")
    assert result.allowed is True
    assert result.remaining == 2


@pytest.mark.asyncio
async def test_burst_consumes_tokens(limiter: RateLimiter) -> None:
    for _ in range(3):
        ok = await limiter.check("user-2")
        assert ok.allowed is True
    blocked = await limiter.check("user-2")
    assert blocked.allowed is False
    assert blocked.remaining == 0
    assert blocked.reset_at >= time.time()


@pytest.mark.asyncio
async def test_reset_clears_bucket(limiter: RateLimiter, fake_redis: MagicMock) -> None:
    await limiter.reset("user-3")
    fake_redis.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_invalid_user_id_raises(limiter: RateLimiter) -> None:
    with pytest.raises(ValueError):
        await limiter.check("")


@pytest.mark.asyncio
async def test_invalid_cost_raises(limiter: RateLimiter) -> None:
    with pytest.raises(ValueError):
        await limiter.check("user-4", cost=0)

from __future__ import annotations

import fnmatch
import time
from typing import Any

import pytest

from src.core.distributed_lock import (
    PipelineAcquireTimeoutError,
    PipelineConcurrencyLimiter,
    PipelineLeaseLostError,
)


class _FailingRedis:
    async def set(self, *args: Any, **kwargs: Any) -> bool:
        raise ConnectionError("redis unavailable")


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.expiries: dict[str, int] = {}
        self.zsets: dict[str, dict[str, int]] = {}

    async def set(self, key: str, value: str, *, nx: bool = False, px: int | None = None) -> bool:
        if nx and key in self.values:
            return False
        self.values[key] = value
        if px is not None:
            self.expiries[key] = px
        return True

    async def zrem(self, key: str, member: str) -> int:
        zset = self.zsets.get(key, {})
        existed = member in zset
        zset.pop(member, None)
        return 1 if existed else 0

    async def eval(self, script: str, keys_count: int, *args: Any) -> int:
        key = str(args[0])
        script_text = " ".join(script.split())
        script_args = args[1:]
        if "ZREMRANGEBYSCORE" in script_text:
            return self._acquire_semaphore(key, script_args)
        if "ZSCORE" in script_text:
            return self._renew_semaphore(key, script_args)
        if "PEXPIRE" in script_text:
            return self._renew_lock(key, script_args)
        if "DEL" in script_text:
            return self._release_lock(key, script_args)
        raise AssertionError(f"unsupported script: {script_text}")

    def _acquire_semaphore(self, key: str, args: tuple[Any, ...]) -> int:
        now_ms = int(args[0])
        limit = int(args[1])
        expires_at_ms = int(args[2])
        token = str(args[3])
        ttl_ms = int(args[4])
        zset = self.zsets.setdefault(key, {})
        self.zsets[key] = {member: score for member, score in zset.items() if score > now_ms}
        if len(self.zsets[key]) >= limit:
            return 0
        self.zsets[key][token] = expires_at_ms
        self.expiries[key] = ttl_ms
        return 1

    def _renew_semaphore(self, key: str, args: tuple[Any, ...]) -> int:
        token = str(args[0])
        expires_at_ms = int(args[1])
        ttl_ms = int(args[2])
        if token not in self.zsets.get(key, {}):
            return 0
        self.zsets[key][token] = expires_at_ms
        self.expiries[key] = ttl_ms
        return 1

    def _renew_lock(self, key: str, args: tuple[Any, ...]) -> int:
        token = str(args[0])
        ttl_ms = int(args[1])
        if self.values.get(key) != token:
            return 0
        self.expiries[key] = ttl_ms
        return 1

    def _release_lock(self, key: str, args: tuple[Any, ...]) -> int:
        token = str(args[0])
        if self.values.get(key) != token:
            return 0
        self.values.pop(key, None)
        return 1

    def keys(self, pattern: str) -> list[str]:
        return [key for key in [*self.values, *self.zsets] if fnmatch.fnmatch(key, pattern)]


@pytest.mark.asyncio
async def test_acquire_creates_owner_lock_and_semaphore_slot() -> None:
    redis = _FakeRedis()
    limiter = PipelineConcurrencyLimiter(redis=redis, namespace="student_chat", max_concurrent=2)

    lease = await limiter.acquire(
        owner_key="student-1",
        wait_timeout_seconds=0.01,
        lease_ttl_seconds=30.0,
    )

    assert redis.keys("pipeline:lock:student_chat:student-1")
    assert len(redis.zsets["pipeline:sem:student_chat"]) == 1
    await lease.release()


@pytest.mark.asyncio
async def test_release_frees_owner_lock_and_semaphore_slot() -> None:
    redis = _FakeRedis()
    limiter = PipelineConcurrencyLimiter(redis=redis, namespace="admin_chat", max_concurrent=1)
    lease = await limiter.acquire(
        owner_key="session-1",
        wait_timeout_seconds=0.01,
        lease_ttl_seconds=30.0,
    )

    await lease.release()

    assert redis.values == {}
    assert redis.zsets["pipeline:sem:admin_chat"] == {}


@pytest.mark.asyncio
async def test_same_owner_is_serialized() -> None:
    redis = _FakeRedis()
    limiter = PipelineConcurrencyLimiter(redis=redis, namespace="student_chat", max_concurrent=2)
    lease = await limiter.acquire(
        owner_key="student-1",
        wait_timeout_seconds=0.01,
        lease_ttl_seconds=30.0,
    )

    with pytest.raises(PipelineAcquireTimeoutError):
        await limiter.acquire(
            owner_key="student-1",
            wait_timeout_seconds=0.01,
            lease_ttl_seconds=30.0,
        )

    await lease.release()


@pytest.mark.asyncio
async def test_global_semaphore_limit_blocks_different_owner() -> None:
    redis = _FakeRedis()
    limiter = PipelineConcurrencyLimiter(redis=redis, namespace="student_chat", max_concurrent=1)
    lease = await limiter.acquire(
        owner_key="student-1",
        wait_timeout_seconds=0.01,
        lease_ttl_seconds=30.0,
    )

    with pytest.raises(PipelineAcquireTimeoutError):
        await limiter.acquire(
            owner_key="student-2",
            wait_timeout_seconds=0.01,
            lease_ttl_seconds=30.0,
        )

    await lease.release()


@pytest.mark.asyncio
async def test_expired_semaphore_entries_are_removed_on_acquire() -> None:
    redis = _FakeRedis()
    redis.zsets["pipeline:sem:student_chat"] = {"old-token": int(time.time() * 1000) - 1}
    limiter = PipelineConcurrencyLimiter(redis=redis, namespace="student_chat", max_concurrent=1)

    lease = await limiter.acquire(
        owner_key="student-1",
        wait_timeout_seconds=0.01,
        lease_ttl_seconds=30.0,
    )

    assert "old-token" not in redis.zsets["pipeline:sem:student_chat"]
    await lease.release()


@pytest.mark.asyncio
async def test_lease_marks_lost_when_renewal_loses_ownership() -> None:
    redis = _FakeRedis()
    limiter = PipelineConcurrencyLimiter(redis=redis, namespace="student_chat", max_concurrent=1)
    lease = await limiter.acquire(
        owner_key="student-1",
        wait_timeout_seconds=0.01,
        lease_ttl_seconds=30.0,
    )
    redis.values[lease.lock_key] = "other-token"

    with pytest.raises(PipelineLeaseLostError):
        await lease._renew_resources()

    await lease.release()


@pytest.mark.asyncio
async def test_redis_error_fails_closed_as_acquire_timeout() -> None:
    limiter = PipelineConcurrencyLimiter(
        redis=_FailingRedis(),
        namespace="student_chat",
        max_concurrent=1,
    )

    with pytest.raises(PipelineAcquireTimeoutError):
        await limiter.acquire(
            owner_key="student-1",
            wait_timeout_seconds=0.01,
            lease_ttl_seconds=30.0,
        )


@pytest.mark.asyncio
async def test_release_is_token_safe() -> None:
    redis = _FakeRedis()
    limiter = PipelineConcurrencyLimiter(redis=redis, namespace="student_chat", max_concurrent=1)
    lease = await limiter.acquire(
        owner_key="student-1",
        wait_timeout_seconds=0.01,
        lease_ttl_seconds=30.0,
    )
    redis.values[lease.lock_key] = "other-token"

    await lease.release()

    assert redis.values[lease.lock_key] == "other-token"

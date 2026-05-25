"""Redis-backed distributed pipeline concurrency control."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, field
from uuid import uuid4

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

_LOCK_RELEASE_SCRIPT = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
end
return 0
"""

_LOCK_RENEW_SCRIPT = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("PEXPIRE", KEYS[1], ARGV[2])
end
return 0
"""

_SEMAPHORE_ACQUIRE_SCRIPT = """
redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", ARGV[1])
if redis.call("ZCARD", KEYS[1]) < tonumber(ARGV[2]) then
    redis.call("ZADD", KEYS[1], ARGV[3], ARGV[4])
    redis.call("PEXPIRE", KEYS[1], ARGV[5])
    return 1
end
return 0
"""

_SEMAPHORE_RENEW_SCRIPT = """
if redis.call("ZSCORE", KEYS[1], ARGV[1]) then
    redis.call("ZADD", KEYS[1], ARGV[2], ARGV[1])
    redis.call("PEXPIRE", KEYS[1], ARGV[3])
    return 1
end
return 0
"""


class PipelineAcquireTimeoutError(TimeoutError):
    """Raised when a distributed pipeline lease cannot be acquired in time."""


class PipelineLeaseLostError(RuntimeError):
    """Raised when a distributed pipeline lease loses ownership."""


@dataclass
class PipelineLease:
    redis: Redis
    lock_key: str
    semaphore_key: str
    token: str
    lease_ttl_seconds: float
    _renew_task: asyncio.Task[None] | None = field(default=None, init=False)
    _released: bool = field(default=False, init=False)
    _lost: asyncio.Event = field(default_factory=asyncio.Event, init=False)

    @property
    def lost(self) -> bool:
        return self._lost.is_set()

    async def wait_lost(self) -> None:
        await self._lost.wait()

    def start_renewal(self) -> None:
        if self._renew_task is None:
            self._renew_task = asyncio.create_task(self._renew_loop())

    async def release(self) -> None:
        if self._released:
            return
        self._released = True
        if self._renew_task is not None:
            self._renew_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._renew_task
        await self._release_resources()

    async def _renew_loop(self) -> None:
        interval = max(0.1, self.lease_ttl_seconds / 3)
        while True:
            await asyncio.sleep(interval)
            try:
                await self._renew_resources()
            except PipelineLeaseLostError:
                self._lost.set()
                logger.error("pipeline lease renewal lost ownership for %s", self.lock_key)
                return
            except Exception:
                self._lost.set()
                logger.exception("pipeline lease renewal failed for %s", self.lock_key)
                return

    async def _renew_resources(self) -> None:
        ttl_ms = _seconds_to_ms(self.lease_ttl_seconds)
        expires_at_ms = _now_ms() + ttl_ms
        lock_renewed = await self.redis.eval(
            _LOCK_RENEW_SCRIPT,
            1,
            self.lock_key,
            self.token,
            str(ttl_ms),
        )
        semaphore_renewed = await self.redis.eval(
            _SEMAPHORE_RENEW_SCRIPT,
            1,
            self.semaphore_key,
            self.token,
            str(expires_at_ms),
            str(ttl_ms),
        )
        if int(lock_renewed or 0) != 1 or int(semaphore_renewed or 0) != 1:
            raise PipelineLeaseLostError("pipeline lease lost ownership")

    async def _release_resources(self) -> None:
        await self.redis.zrem(self.semaphore_key, self.token)
        await self.redis.eval(
            _LOCK_RELEASE_SCRIPT,
            1,
            self.lock_key,
            self.token,
        )


class PipelineConcurrencyLimiter:
    def __init__(self, *, redis: Redis, namespace: str, max_concurrent: int) -> None:
        if not namespace:
            raise ValueError("namespace is required")
        if max_concurrent < 1:
            raise ValueError("max_concurrent must be positive")
        self.redis = redis
        self.namespace = namespace
        self.max_concurrent = max_concurrent
        self.semaphore_key = f"pipeline:sem:{namespace}"

    async def acquire(
        self,
        *,
        owner_key: str,
        wait_timeout_seconds: float,
        lease_ttl_seconds: float,
    ) -> PipelineLease:
        if not owner_key:
            raise ValueError("owner_key is required")
        deadline = time.monotonic() + wait_timeout_seconds
        lock_key = f"pipeline:lock:{self.namespace}:{owner_key}"
        token = uuid4().hex
        while True:
            try:
                lease = await self._try_acquire(
                    lock_key=lock_key,
                    token=token,
                    lease_ttl_seconds=lease_ttl_seconds,
                )
            except Exception as exc:
                raise PipelineAcquireTimeoutError("pipeline busy") from exc
            if lease is not None:
                lease.start_renewal()
                return lease
            if time.monotonic() >= deadline:
                raise PipelineAcquireTimeoutError("pipeline busy")
            await asyncio.sleep(min(0.05, max(0.0, deadline - time.monotonic())))

    async def _try_acquire(
        self,
        *,
        lock_key: str,
        token: str,
        lease_ttl_seconds: float,
    ) -> PipelineLease | None:
        ttl_ms = _seconds_to_ms(lease_ttl_seconds)
        lock_acquired = await self.redis.set(lock_key, token, nx=True, px=ttl_ms)
        if not lock_acquired:
            return None
        semaphore_acquired = False
        try:
            now_ms = _now_ms()
            expires_at_ms = now_ms + ttl_ms
            semaphore_acquired = bool(
                await self.redis.eval(
                    _SEMAPHORE_ACQUIRE_SCRIPT,
                    1,
                    self.semaphore_key,
                    str(now_ms),
                    str(self.max_concurrent),
                    str(expires_at_ms),
                    token,
                    str(ttl_ms),
                )
            )
            if not semaphore_acquired:
                return None
            return PipelineLease(
                redis=self.redis,
                lock_key=lock_key,
                semaphore_key=self.semaphore_key,
                token=token,
                lease_ttl_seconds=lease_ttl_seconds,
            )
        finally:
            if not semaphore_acquired:
                await self.redis.eval(_LOCK_RELEASE_SCRIPT, 1, lock_key, token)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _seconds_to_ms(seconds: float) -> int:
    return max(1, int(seconds * 1000))

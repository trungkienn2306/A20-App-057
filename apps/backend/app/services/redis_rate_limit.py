import logging
import time
from threading import Lock
from typing import Dict, Tuple

import redis.asyncio as aioredis
from redis.asyncio.connection import ConnectionPool

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION_SECONDS = 15 * 60  # 15 minutes
ATTEMPT_WINDOW_SECONDS = 15 * 60

# ---------------------------------------------------------------------------
# Module-level Redis connection pool (one pool for the process lifetime)
# ---------------------------------------------------------------------------
_pool: ConnectionPool | None = None
_pool_lock = Lock()


def _get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = aioredis.ConnectionPool.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1,
                    max_connections=10,
                )
    return _pool


def _get_redis_client() -> aioredis.Redis:
    """Return a Redis client that reuses the module-level connection pool."""
    return aioredis.Redis(connection_pool=_get_pool())


# ---------------------------------------------------------------------------
# In-memory fallback (used when Redis is unavailable)
# Stores: { key -> (value, expire_at_monotonic) }
# ---------------------------------------------------------------------------
_mem_store: Dict[str, Tuple[int, float]] = {}
_mem_lock = Lock()


def _mem_get(key: str) -> int | None:
    with _mem_lock:
        entry = _mem_store.get(key)
        if entry is None:
            return None
        value, expire_at = entry
        if time.monotonic() > expire_at:
            del _mem_store[key]
            return None
        return value


def _mem_incr(key: str, ttl: int) -> int:
    with _mem_lock:
        now = time.monotonic()
        entry = _mem_store.get(key)
        if entry is None or now > entry[1]:
            # New or expired — start fresh but preserve original TTL window
            _mem_store[key] = (1, now + ttl)
            return 1
        new_value = entry[0] + 1
        _mem_store[key] = (new_value, entry[1])  # keep original expiry
        return new_value


def _mem_set(key: str, value: int, ttl: int) -> None:
    with _mem_lock:
        _mem_store[key] = (value, time.monotonic() + ttl)


def _mem_exists(key: str) -> bool:
    return _mem_get(key) is not None


def _mem_delete(*keys: str) -> None:
    with _mem_lock:
        for key in keys:
            _mem_store.pop(key, None)


# ---------------------------------------------------------------------------
# Key helpers
# ---------------------------------------------------------------------------

def _fail_key(email: str) -> str:
    return f"login_fail:{email}"


def _lock_key(email: str) -> str:
    return f"login_lock:{email}"


def _allow_memory_fallback() -> bool:
    return not settings.is_production


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def is_locked_out(email: str) -> bool:
    """Return True if the email address is currently rate-limited."""
    r = _get_redis_client()
    try:
        await r.ping()
        return await r.exists(_lock_key(email)) == 1
    except Exception as exc:
        if not _allow_memory_fallback():
            logger.error("Redis unavailable in is_locked_out: %s", exc)
            return True
        logger.warning("Redis unavailable in is_locked_out — using in-memory fallback: %s", exc)
        return _mem_exists(_lock_key(email))


async def record_failed_attempt(email: str) -> int:
    """
    Increment failure counter.
    Locks the account for LOCKOUT_DURATION_SECONDS after MAX_FAILED_ATTEMPTS.
    Returns the current failure count.
    """
    r = _get_redis_client()
    try:
        await r.ping()
        key = _fail_key(email)
        count = await r.incr(key)
        if count == 1:
            await r.expire(key, ATTEMPT_WINDOW_SECONDS)
        if count >= MAX_FAILED_ATTEMPTS:
            await r.set(_lock_key(email), "1", ex=LOCKOUT_DURATION_SECONDS)
        return count
    except Exception as exc:
        if not _allow_memory_fallback():
            logger.error("Redis unavailable in record_failed_attempt: %s", exc)
            return MAX_FAILED_ATTEMPTS
        logger.warning("Redis unavailable in record_failed_attempt — using in-memory fallback: %s", exc)
        count = _mem_incr(_fail_key(email), ATTEMPT_WINDOW_SECONDS)
        if count >= MAX_FAILED_ATTEMPTS:
            _mem_set(_lock_key(email), 1, LOCKOUT_DURATION_SECONDS)
        return count


async def reset_failed_attempts(email: str) -> None:
    """Clear failure counter and lock on successful login."""
    r = _get_redis_client()
    try:
        await r.ping()
        await r.delete(_fail_key(email), _lock_key(email))
    except Exception as exc:
        if not _allow_memory_fallback():
            logger.error("Redis unavailable in reset_failed_attempts: %s", exc)
            return
        logger.warning("Redis unavailable in reset_failed_attempts — using in-memory fallback: %s", exc)
        _mem_delete(_fail_key(email), _lock_key(email))

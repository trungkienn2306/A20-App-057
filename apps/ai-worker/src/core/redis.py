"""Async Redis client factory."""
from __future__ import annotations

import logging

from redis.asyncio import Redis, from_url

from src.core.config import get_settings

logger = logging.getLogger(__name__)

_redis: Redis | None = None


def get_redis() -> Redis:
    """Return a process-wide Redis client (lazy-initialised)."""
    global _redis
    if _redis is None:
        settings = get_settings()
        _redis = from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis


async def close_redis() -> None:
    """Close the Redis connection on shutdown."""
    global _redis
    if _redis is not None:
        try:
            await _redis.aclose()
        except RuntimeError as exc:
            logger.warning("Redis cleanup skipped: %s", exc)
        finally:
            _redis = None

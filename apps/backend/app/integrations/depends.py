"""
FastAPI dependencies for External Integration Service.

Provides a per-request ExternalIntegrationService via Depends().
Redis cache uses a shared process-level client initialized during app startup,
closed during shutdown, and lazily retried by readiness checks if unavailable.

Usage in endpoints:
    async def my_endpoint(
        integration: ExternalIntegrationService = Depends(get_integration_service),
    ): ...
"""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncGenerator

import redis.asyncio as aioredis

from app.core.config import get_settings
from app.integrations.cache import IntegrationCache
from app.integrations.factory import AdapterFactory
from app.integrations.service import ExternalIntegrationService

logger = logging.getLogger(__name__)
_redis_client: aioredis.Redis | None = None
_redis_reconnect_lock = asyncio.Lock()


async def _init_integration_redis_pool_unlocked() -> None:
    global _redis_client
    if _redis_client is not None:
        return

    settings = get_settings()
    try:
        client = aioredis.from_url(settings.redis_url, decode_responses=True)
        await client.ping()
        _redis_client = client
    except Exception as exc:
        if settings.is_production:
            raise RuntimeError("Redis is required in production") from exc
        logger.warning("Integration Redis init failed, falling back to no-cache mode: %s", exc)
        _redis_client = None


async def init_integration_redis_pool() -> None:
    """Initialize shared Redis client once at startup."""
    async with _redis_reconnect_lock:
        await _init_integration_redis_pool_unlocked()


async def close_integration_redis_pool() -> None:
    """Close shared Redis client on app shutdown."""
    global _redis_client
    async with _redis_reconnect_lock:
        if _redis_client is not None:
            await _redis_client.aclose()
            _redis_client = None


async def ping_integration_redis() -> bool:
    if _redis_client is None:
        async with _redis_reconnect_lock:
            if _redis_client is None:
                await _init_integration_redis_pool_unlocked()

    if _redis_client is None:
        return False

    try:
        await _redis_client.ping()
        return True
    except Exception:
        return False


async def get_integration_service() -> AsyncGenerator[ExternalIntegrationService, None]:
    """
    FastAPI dependency that yields a fully-wired ExternalIntegrationService.

    Uses the shared Redis cache client when available.
    Redis errors outside production fall back to a no-cache service.
    """
    settings = get_settings()
    if _redis_client is not None:
        cache = IntegrationCache(_redis_client)
    else:
        # Redis unavailable — use a no-op cache wrapper
        cache = _NoOpCache()  # type: ignore[assignment]

    factory = AdapterFactory(settings)
    service = ExternalIntegrationService(factory=factory, cache=cache)

    yield service


class _NoOpCache(IntegrationCache):
    """
    Fallback cache that always misses — used when Redis is unreachable.
    Allows the integration service to work without Redis (adapter calls go through).
    """

    def __init__(self) -> None:  # type: ignore[override]
        pass

    async def get(self, *args, **kwargs):  # type: ignore[override]
        return None

    async def set(self, *args, **kwargs) -> None:  # type: ignore[override]
        pass

    async def invalidate(self, *args, **kwargs) -> None:  # type: ignore[override]
        pass

"""
Redis TTL cache wrapper for integration adapter responses.

Key format:  integration:{adapter}:v1:{entity_type}:{entity_id}
  Examples:
    integration:sis:v1:student:SV2021001
    integration:hrm:v1:staff:NV001

Versioning (v1) lets us bust the cache namespace without flushing all Redis keys
— just bump the version when the schema changes.
"""
from __future__ import annotations

import json
import logging
from typing import Any

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

_KEY_TEMPLATE = "integration:{adapter}:v1:{mode}:{entity_type}:{entity_id}"


class IntegrationCache:
    """
    Thin async Redis cache for external integration responses.

    All values are stored as JSON strings.  A get miss returns None; the caller
    is responsible for fetching from the upstream adapter and calling set().

    Errors are swallowed and logged so that a Redis outage never blocks the
    document submission flow.
    """

    def __init__(self, redis_client: aioredis.Redis) -> None:
        self._redis = redis_client

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def build_key(adapter: str, mode: str, entity_type: str, entity_id: str) -> str:
        return _KEY_TEMPLATE.format(
            adapter=adapter,
            mode=mode or "na",
            entity_type=entity_type,
            entity_id=entity_id,
        )

    # ── public API ────────────────────────────────────────────────────────────

    async def get(
        self,
        adapter: str,
        mode: str,
        entity_type: str,
        entity_id: str,
    ) -> dict[str, Any] | None:
        """Return cached dict, or None on miss / error."""
        key = self.build_key(adapter, mode, entity_type, entity_id)
        try:
            raw = await self._redis.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:  # pragma: no cover
            logger.warning("IntegrationCache.get failed for %s: %s", key, exc)
            return None

    async def set(
        self,
        adapter: str,
        mode: str,
        entity_type: str,
        entity_id: str,
        value: dict[str, Any],
        ttl_seconds: int,
    ) -> None:
        """Persist value as JSON with a TTL.  Errors are silently logged."""
        key = self.build_key(adapter, mode, entity_type, entity_id)
        try:
            await self._redis.setex(key, ttl_seconds, json.dumps(value, ensure_ascii=False))
        except Exception as exc:  # pragma: no cover
            logger.warning("IntegrationCache.set failed for %s: %s", key, exc)

    async def invalidate(self, adapter: str, mode: str, entity_type: str, entity_id: str) -> None:
        """Remove a specific cache entry (e.g. after a profile update)."""
        key = self.build_key(adapter, mode, entity_type, entity_id)
        try:
            await self._redis.delete(key)
        except Exception as exc:  # pragma: no cover
            logger.warning("IntegrationCache.invalidate failed for %s: %s", key, exc)

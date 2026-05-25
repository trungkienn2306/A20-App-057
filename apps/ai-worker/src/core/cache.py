"""Redis-backed cache helpers for chatbot metadata."""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from src.core.config import get_settings
from src.core.redis import get_redis

logger = logging.getLogger(__name__)


def _is_enabled() -> bool:
    return bool(get_settings().chatbot_cache_enabled)


def _safe_key_label(key: str) -> str:
    namespace = key.rsplit(":", 1)[0]
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{namespace}:sha256:{digest}"


async def cache_get_text(key: str) -> str | None:
    if not _is_enabled():
        return None
    try:
        value = await get_redis().get(key)
    except Exception:  # noqa: BLE001
        logger.warning("Redis cache get failed for key %s", _safe_key_label(key), exc_info=True)
        return None
    return value if isinstance(value, str) else None


async def cache_set_text(key: str, value: str, ttl_seconds: int) -> None:
    if not _is_enabled():
        return
    try:
        await get_redis().set(key, value, ex=ttl_seconds)
    except Exception:  # noqa: BLE001
        logger.warning("Redis cache set failed for key %s", _safe_key_label(key), exc_info=True)


async def cache_get_json(key: str) -> Any | None:
    value = await cache_get_text(key)
    if value is None:
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        logger.warning("Redis cache JSON decode failed for key %s", key)
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int) -> None:
    try:
        payload = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        logger.warning("Redis cache JSON encode failed for key %s", _safe_key_label(key))
        return
    await cache_set_text(key, payload, ttl_seconds)

"""Unit tests for Redis cache helpers."""
from __future__ import annotations

import pytest

from src.core import cache


class _FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.set_calls: list[tuple[str, str, int]] = []

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def set(self, key: str, value: str, ex: int) -> None:
        self.values = {**self.values, key: value}
        self.set_calls = [*self.set_calls, (key, value, ex)]


class _FailingRedis:
    async def get(self, key: str) -> str | None:
        raise RuntimeError("redis down")

    async def set(self, key: str, value: str, ex: int) -> None:
        raise RuntimeError("redis down")


class _Settings:
    def __init__(self, enabled: bool = True) -> None:
        self.chatbot_cache_enabled = enabled


def _patch_cache(monkeypatch: pytest.MonkeyPatch, redis_client: object, enabled: bool = True) -> None:
    monkeypatch.setattr(cache, "get_settings", lambda: _Settings(enabled))
    monkeypatch.setattr(cache, "get_redis", lambda: redis_client)


@pytest.mark.asyncio
async def test_cache_text_round_trip_with_ttl(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_client = _FakeRedis()
    _patch_cache(monkeypatch, redis_client)

    assert await cache.cache_get_text("chatbot:test") is None

    await cache.cache_set_text("chatbot:test", "xin chào", 600)

    assert await cache.cache_get_text("chatbot:test") == "xin chào"
    assert redis_client.set_calls == [("chatbot:test", "xin chào", 600)]


@pytest.mark.asyncio
async def test_cache_json_preserves_vietnamese_text(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_client = _FakeRedis()
    _patch_cache(monkeypatch, redis_client)

    await cache.cache_set_json("chatbot:json", {"name": "Phòng Đào tạo"}, 1800)

    assert "Phòng Đào tạo" in redis_client.values["chatbot:json"]
    assert await cache.cache_get_json("chatbot:json") == {"name": "Phòng Đào tạo"}


@pytest.mark.asyncio
async def test_cache_json_invalid_payload_is_miss(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_client = _FakeRedis()
    redis_client.values = {"chatbot:json": "not-json"}
    _patch_cache(monkeypatch, redis_client)

    assert await cache.cache_get_json("chatbot:json") is None


@pytest.mark.asyncio
async def test_cache_disabled_returns_miss_without_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_client = _FakeRedis()
    redis_client.values = {"chatbot:test": "cached"}
    _patch_cache(monkeypatch, redis_client, enabled=False)

    assert await cache.cache_get_text("chatbot:test") is None

    await cache.cache_set_text("chatbot:new", "value", 600)

    assert "chatbot:new" not in redis_client.values


@pytest.mark.asyncio
async def test_cache_redis_failure_is_miss(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_cache(monkeypatch, _FailingRedis())

    assert await cache.cache_get_text("chatbot:test") is None
    await cache.cache_set_text("chatbot:test", "value", 600)


@pytest.mark.asyncio
async def test_cache_json_encode_failure_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    redis_client = _FakeRedis()
    _patch_cache(monkeypatch, redis_client)

    await cache.cache_set_json("chatbot:json", {"bad": object()}, 600)

    assert redis_client.values == {}

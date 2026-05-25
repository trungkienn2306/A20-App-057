from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.integrations import depends as integration_depends


@pytest.mark.anyio
async def test_integration_depends_reuses_single_redis_client(monkeypatch):
    fake_client = SimpleNamespace(
        ping=AsyncMock(return_value=True),
        aclose=AsyncMock(return_value=None),
    )
    from_url_mock = MagicMock(return_value=fake_client)
    monkeypatch.setattr(integration_depends.aioredis, "from_url", from_url_mock)

    await integration_depends.close_integration_redis_pool()
    await integration_depends.init_integration_redis_pool()

    gen1 = integration_depends.get_integration_service()
    service1 = await anext(gen1)
    assert service1 is not None
    await gen1.aclose()

    gen2 = integration_depends.get_integration_service()
    service2 = await anext(gen2)
    assert service2 is not None
    await gen2.aclose()

    assert from_url_mock.call_count == 1

    await integration_depends.close_integration_redis_pool()
    fake_client.aclose.assert_awaited_once()


@pytest.mark.anyio
async def test_integration_depends_fallbacks_to_noop_cache_when_redis_down(monkeypatch):
    from_url_mock = MagicMock(side_effect=RuntimeError("redis down"))
    monkeypatch.setattr(integration_depends.aioredis, "from_url", from_url_mock)

    await integration_depends.close_integration_redis_pool()
    await integration_depends.init_integration_redis_pool()

    gen = integration_depends.get_integration_service()
    service = await anext(gen)
    assert service._cache.__class__.__name__ == "_NoOpCache"
    await gen.aclose()

    assert from_url_mock.call_count == 1

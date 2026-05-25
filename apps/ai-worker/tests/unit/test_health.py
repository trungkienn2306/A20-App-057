from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from src.main import create_app


def test_healthz_returns_ok(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.main.get_settings",
        lambda: SimpleNamespace(cors_origins=["http://localhost:3000"]),
    )

    response = TestClient(create_app()).get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "ai-worker"}


@pytest.mark.asyncio
async def test_readyz_reports_unready_when_redis_fails(monkeypatch) -> None:
    redis = AsyncMock()
    redis.ping.side_effect = RuntimeError("redis down")
    settings = SimpleNamespace(
        backend_internal_api_url="http://backend",
        backend_callback_timeout_seconds=1,
        validate_runtime_config=lambda: None,
        is_production=False,
    )

    class _Client:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url: str):
            return SimpleNamespace(status_code=200)

    monkeypatch.setattr("src.api.health.get_settings", lambda: settings)
    monkeypatch.setattr("src.api.health.get_redis", lambda: redis)
    monkeypatch.setattr("src.api.health.httpx.AsyncClient", _Client)
    monkeypatch.setattr(
        "src.main.get_settings",
        lambda: SimpleNamespace(cors_origins=["http://localhost:3000"]),
    )

    response = TestClient(create_app()).get("/readyz")

    assert response.status_code == 503
    assert response.json()["checks"]["redis"] is False

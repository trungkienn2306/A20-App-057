"""Health, readiness, and metrics endpoints for the AI Worker service."""
from __future__ import annotations

import httpx
from fastapi import APIRouter, Response, status

from src.core.config import get_settings
from src.core.metrics import metrics
from src.core.redis import get_redis

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "ai-worker"}


@router.get("/health")
async def legacy_health() -> dict[str, str]:
    return await healthz()


@router.get("/readyz")
async def readyz(response: Response) -> dict[str, object]:
    settings = get_settings()
    checks: dict[str, bool] = {"redis": False, "backend": False, "config": False}

    try:
        settings.validate_runtime_config()
        checks["config"] = True
    except ValueError:
        checks["config"] = False

    try:
        await get_redis().ping()
        checks["redis"] = True
    except Exception:  # noqa: BLE001
        checks["redis"] = False

    try:
        async with httpx.AsyncClient(timeout=settings.backend_callback_timeout_seconds) as client:
            backend_response = await client.get(f"{settings.backend_internal_api_url.rstrip('/')}/api/health")
            checks["backend"] = backend_response.status_code < 500
    except Exception:  # noqa: BLE001
        checks["backend"] = False

    ready = all(checks.values())
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    body: dict[str, object] = {"status": "ready" if ready else "not_ready"}
    if not settings.is_production:
        body["checks"] = checks
    return body


@router.get("/metrics")
async def metrics_snapshot() -> dict[str, dict[str, float | int]]:
    return metrics.snapshot()

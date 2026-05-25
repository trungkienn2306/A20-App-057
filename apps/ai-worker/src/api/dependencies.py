"""Shared API dependency helpers."""
from __future__ import annotations

from fastapi import HTTPException, Request, status

from src.core.rate_limiter import RateLimiter
from src.core.redis import get_redis


def request_subject(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",", maxsplit=1)[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


async def enforce_expensive_route_rate_limit(request: Request, *, cost: int = 1) -> None:
    limiter = RateLimiter(get_redis(), key_prefix="rate:ai-worker:expensive")
    result = await limiter.check(request_subject(request), cost=cost)
    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(max(1, int(result.reset_at)))},
        )

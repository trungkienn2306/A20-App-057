"""JWT verification helpers (shared secret with backend)."""
from __future__ import annotations

from typing import Any

from jose import JWTError, jwt

from src.core.config import get_settings


class InvalidTokenError(Exception):
    """Raised when a JWT cannot be verified or decoded."""


def verify_jwt_token(token: str, *, allowed_roles: set[str] | None = None) -> dict[str, Any]:
    """Verify *token* against the shared backend secret and return its payload."""
    settings = get_settings()
    if not settings.jwt_secret_key:
        raise InvalidTokenError("JWT secret key is not configured")

    decode_options = {"verify_aud": bool(settings.jwt_audience)}
    kwargs: dict[str, Any] = {"options": decode_options}
    if settings.jwt_issuer:
        kwargs["issuer"] = settings.jwt_issuer
    if settings.jwt_audience:
        kwargs["audience"] = settings.jwt_audience

    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            **kwargs,
        )
    except JWTError as exc:  # pragma: no cover - simple delegation
        raise InvalidTokenError(str(exc)) from exc

    if payload.get("type") != "access":
        raise InvalidTokenError("token type must be access")

    role = str(payload.get("role") or payload.get("scope") or "")
    if allowed_roles and role not in allowed_roles:
        raise InvalidTokenError("token role is not allowed")
    return payload

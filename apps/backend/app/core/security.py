"""
Security utilities — authentication, password hashing, JWT operations, and RBAC.

Combines:
- Dev1 (origin/dev): hash_password, verify_password, create_access_token,
  create_refresh_token, decode_access_token, decode_refresh_token, token type validation
- Dev2 (HEAD): UserContext dataclass, get_current_user FastAPI dependency,
  require_role factory and convenience shortcuts
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"


# ── Password hashing ──────────────────────────────────────────────────────────

def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    return _pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against its bcrypt hash."""
    return _pwd_context.verify(plain_password, hashed_password)


# ── JWT creation ──────────────────────────────────────────────────────────────

def _create_token(
    payload: dict[str, Any],
    token_type: str,
    expires_delta: timedelta,
) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + expires_delta
    data = {
        **payload,
        "type": token_type,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    if settings.jwt_issuer:
        data["iss"] = settings.jwt_issuer
    if settings.jwt_audience:
        data["aud"] = settings.jwt_audience
    return jwt.encode(data, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: UUID, role: str, dept_id: Optional[UUID]) -> str:
    """Create a short-lived JWT access token containing id, role, dept_id."""
    settings = get_settings()
    return _create_token(
        payload={
            "sub": str(user_id),
            "id": str(user_id),
            "role": role,
            "dept_id": str(dept_id) if dept_id else None,
        },
        token_type=ACCESS_TOKEN_TYPE,
        expires_delta=timedelta(minutes=settings.jwt_access_token_expire_minutes),
    )


def create_refresh_token(user_id: UUID) -> str:
    """Create a long-lived JWT refresh token."""
    settings = get_settings()
    return _create_token(
        payload={"sub": str(user_id)},
        token_type=REFRESH_TOKEN_TYPE,
        expires_delta=timedelta(days=settings.jwt_refresh_token_expire_days),
    )


# ── JWT decoding ──────────────────────────────────────────────────────────────

def _jwt_decode_kwargs(settings: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"options": {"verify_aud": bool(settings.jwt_audience)}}
    if settings.jwt_issuer:
        kwargs["issuer"] = settings.jwt_issuer
    if settings.jwt_audience:
        kwargs["audience"] = settings.jwt_audience
    return kwargs


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token. Raises JWTError on failure."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        **_jwt_decode_kwargs(settings),
    )
    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise JWTError("Invalid token type")
    return payload


def decode_refresh_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT refresh token. Raises JWTError on failure."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        **_jwt_decode_kwargs(settings),
    )
    if payload.get("type") != REFRESH_TOKEN_TYPE:
        raise JWTError("Invalid token type")
    return payload


def _decode_token_raw(token: str) -> dict:
    """Internal: decode access token for FastAPI dependency.

    Delegates to decode_access_token to enforce token type validation —
    only tokens with type == "access" are accepted. Refresh tokens will
    be rejected to prevent token-type confusion attacks.
    """
    try:
        return decode_access_token(token)
    except JWTError as exc:
        logger.warning("JWT decode failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "AUTH_INVALID_TOKEN",
                "message": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục.",
                "status_code": 401,
            },
            headers={"WWW-Authenticate": "Bearer"},
        )


# ── User context ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class UserContext:
    """Immutable snapshot of the authenticated user extracted from JWT."""

    id: UUID
    role: str
    dept_id: Optional[UUID]
    email: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"

    @property
    def is_staff_or_approver(self) -> bool:
        return self.role in ("STAFF", "APPROVER")

    @property
    def is_student(self) -> bool:
        return self.role == "STUDENT"


# ── FastAPI dependency ────────────────────────────────────────────────────────

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> UserContext:
    """
    FastAPI dependency — extracts and validates JWT, returns UserContext.
    Raises HTTP 401 if token is missing or invalid.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "AUTH_INVALID_TOKEN",
                "message": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục.",
                "status_code": 401,
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = _decode_token_raw(credentials.credentials)

    try:
        # Support both "id" and "sub" claim names
        raw_id = payload.get("id") or payload.get("sub")
        user_id = UUID(str(raw_id))
        role = payload["role"]
        raw_dept = payload.get("dept_id")
        dept_id = UUID(str(raw_dept)) if raw_dept else None
    except (KeyError, ValueError) as exc:
        logger.warning("JWT payload malformed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error_code": "AUTH_INVALID_TOKEN",
                "message": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục.",
                "status_code": 401,
            },
        )

    return UserContext(id=user_id, role=role, dept_id=dept_id, email=payload.get("email", ""))


def verify_internal_api_key(x_api_key: str = Header(default="")) -> None:
    settings = get_settings()
    expected = settings.backend_api_key.strip()
    if not expected:
        if settings.allow_insecure_internal_callbacks and not settings.is_production:
            logger.warning("Internal API key is not configured; allowing callback by explicit local override")
            return
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Internal API key is not configured",
        )
    if not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid API key")


def require_role(*allowed_roles: str):
    """
    FastAPI dependency factory for role-based access control.

    Usage:
        @router.get("/admin/x", dependencies=[Depends(require_role("ADMIN"))])

    Or as a parameter:
        async def endpoint(user: UserContext = Depends(require_role("STAFF", "APPROVER"))):
    """

    async def _checker(
        current_user: UserContext = Depends(get_current_user),
    ) -> UserContext:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error_code": "AUTH_FORBIDDEN_ROLE",
                    "message": "Bạn không có quyền truy cập vào khu vực hoặc chức năng này.",
                    "status_code": 403,
                },
            )
        return current_user

    return _checker


# ── Convenience aliases ───────────────────────────────────────────────────────

require_admin = require_role("ADMIN")
require_staff = require_role("STAFF", "APPROVER", "ADMIN")
require_approver = require_role("APPROVER", "ADMIN")

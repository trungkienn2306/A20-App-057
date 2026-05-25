"""
Unit tests for app.core.security — JWT decode and RBAC.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from jose import jwt

from app.core.config import get_settings
from app.core.security import UserContext, create_access_token, get_current_user, require_role


def _make_valid_token(
    user_id: uuid.UUID | None = None,
    role: str = "STAFF",
    dept_id: uuid.UUID | None = None,
    expired: bool = False,
) -> str:
    settings = get_settings()
    uid = user_id or uuid.uuid4()
    exp = datetime.now(tz=timezone.utc) + (
        timedelta(seconds=-1) if expired else timedelta(hours=1)
    )
    payload = {
        "sub": str(uid),
        "role": role,
        "dept_id": str(dept_id) if dept_id else None,
        "email": f"{role.lower()}@test.local",
        "type": "access",
        "exp": exp,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


class TestUserContext:
    def test_is_admin(self):
        ctx = UserContext(id=uuid.uuid4(), role="ADMIN", dept_id=None, email="a@b.c")
        assert ctx.is_admin is True
        assert ctx.is_staff_or_approver is False
        assert ctx.is_student is False

    def test_is_staff(self):
        ctx = UserContext(
            id=uuid.uuid4(), role="STAFF", dept_id=uuid.uuid4(), email="s@b.c"
        )
        assert ctx.is_admin is False
        assert ctx.is_staff_or_approver is True
        assert ctx.is_student is False

    def test_is_student(self):
        ctx = UserContext(id=uuid.uuid4(), role="STUDENT", dept_id=None, email="st@b.c")
        assert ctx.is_admin is False
        assert ctx.is_staff_or_approver is False
        assert ctx.is_student is True


class TestGetCurrentUser:
    @pytest.mark.asyncio
    async def test_valid_token_returns_context(self):
        uid = uuid.uuid4()
        token = create_access_token(user_id=uid, role="ADMIN", dept_id=None)
        # Simulate FastAPI dependency injection manually
        from fastapi.security import HTTPAuthorizationCredentials

        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        ctx = await get_current_user(creds)

        assert ctx.id == uid
        assert ctx.role == "ADMIN"

    @pytest.mark.asyncio
    async def test_expired_token_raises_401(self):
        token = _make_valid_token(expired=True)
        from fastapi.security import HTTPAuthorizationCredentials

        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(creds)
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_invalid_token_raises_401(self):
        from fastapi.security import HTTPAuthorizationCredentials

        creds = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials="not.a.valid.token"
        )
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(creds)
        assert exc_info.value.status_code == 401


class TestRequireRole:
    @pytest.mark.asyncio
    async def test_allowed_role_passes(self):
        uid = uuid.uuid4()
        ctx = UserContext(id=uid, role="ADMIN", dept_id=None, email="a@b.c")
        checker = require_role("ADMIN", "STAFF")
        result = await checker(current_user=ctx)
        assert result == ctx

    @pytest.mark.asyncio
    async def test_disallowed_role_raises_403(self):
        ctx = UserContext(id=uuid.uuid4(), role="STUDENT", dept_id=None, email="s@b.c")
        checker = require_role("ADMIN", "STAFF")
        with pytest.raises(HTTPException) as exc_info:
            await checker(current_user=ctx)
        assert exc_info.value.status_code == 403

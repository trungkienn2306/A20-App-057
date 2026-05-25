from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import Department
from app.models.enums import DepartmentType, UserRole, UserStatus
from app.models.user import User
from app.schemas.user import UserUpdate
from app.services.user_service import update_user


async def _create_dept(session: AsyncSession, code: str) -> Department:
    dept = Department(name=f"Dept {code}", code=code, type=DepartmentType.OFFICE)
    session.add(dept)
    await session.commit()
    await session.refresh(dept)
    return dept


async def _create_user(
    session: AsyncSession,
    *,
    role: UserRole,
    dept_id: uuid.UUID | None,
    student_id: str | None = None,
) -> User:
    user = User(
        email=f"{uuid.uuid4().hex[:8]}@test.local",
        hashed_password="hashed",
        full_name="Test User",
        role=role,
        status=UserStatus.ACTIVE,
        dept_id=dept_id,
        current_dept_id=dept_id,
        student_id=student_id,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@pytest.mark.anyio
async def test_update_user_rejects_student_id_for_non_student(session: AsyncSession):
    dept = await _create_dept(session, "OFF_STAFF_A")
    user = await _create_user(session, role=UserRole.STAFF, dept_id=dept.id)

    with pytest.raises(HTTPException) as exc:
        await update_user(
            user_id=user.id,
            payload=UserUpdate(student_id="SV999999"),
            session=session,
        )

    assert exc.value.status_code == 422
    assert exc.value.detail["error_code"] == "VALIDATION_STUDENT_ID_FORBIDDEN"


@pytest.mark.anyio
async def test_update_user_allows_clearing_student_id_for_non_student(session: AsyncSession):
    dept = await _create_dept(session, "OFF_STAFF_B")
    user = await _create_user(
        session,
        role=UserRole.STAFF,
        dept_id=dept.id,
        student_id="LEGACY_SHOULD_CLEAR",
    )

    updated = await update_user(
        user_id=user.id,
        payload=UserUpdate(student_id=None),
        session=session,
    )

    assert updated.student_id is None


@pytest.mark.anyio
async def test_update_user_allows_student_role_to_set_student_id(session: AsyncSession):
    user = await _create_user(session, role=UserRole.STUDENT, dept_id=None)

    updated = await update_user(
        user_id=user.id,
        payload=UserUpdate(student_id="SV2026001"),
        session=session,
    )

    assert updated.student_id == "SV2026001"

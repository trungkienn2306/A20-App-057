"""Integration tests for admin user API datetime serialization."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from app.models.department import Department
from app.models.enums import DepartmentType, UserRole, UserStatus
from app.models.user import User


def _has_timezone_suffix(value: str) -> bool:
    return value.endswith("Z") or value.endswith("+00:00")


async def _create_department(session, code: str = "ADM_USER") -> Department:
    dept = Department(
        name=f"Admin User Dept {code}",
        code=code,
        type=DepartmentType.OFFICE,
    )
    session.add(dept)
    await session.commit()
    await session.refresh(dept)
    return dept


async def _create_user(session, *, email: str, role: UserRole = UserRole.STAFF) -> User:
    user = User(
        email=email,
        hashed_password="hashed",
        full_name="Admin User Test",
        role=role,
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


def _assert_user_timestamps_are_aware(data: dict) -> None:
    assert _has_timezone_suffix(data["created_at"])
    assert _has_timezone_suffix(data["updated_at"])


class TestAdminUsersDatetimeSerialization:
    @pytest.mark.asyncio
    async def test_create_user_returns_timezone_aware_timestamps(
        self,
        client: AsyncClient,
        admin_headers: dict,
        session,
    ):
        dept = await _create_department(session, code=f"ADM_{uuid.uuid4().hex[:6]}")

        res = await client.post(
            "/api/v1/admin/users",
            headers=admin_headers,
            json={
                "email": f"staff-{uuid.uuid4().hex[:8]}@example.com",
                "password": "password123",
                "full_name": "Staff User",
                "role": "STAFF",
                "dept_id": str(dept.id),
            },
        )

        assert res.status_code == 201, res.text
        _assert_user_timestamps_are_aware(res.json())

    @pytest.mark.asyncio
    async def test_get_update_and_list_users_return_timezone_aware_timestamps(
        self,
        client: AsyncClient,
        admin_headers: dict,
        session,
    ):
        user = await _create_user(
            session,
            email=f"staff-{uuid.uuid4().hex[:8]}@example.com",
        )

        get_res = await client.get(f"/api/v1/admin/users/{user.id}", headers=admin_headers)
        assert get_res.status_code == 200
        _assert_user_timestamps_are_aware(get_res.json())

        update_res = await client.put(
            f"/api/v1/admin/users/{user.id}",
            headers=admin_headers,
            json={"full_name": "Updated Staff User"},
        )
        assert update_res.status_code == 200
        _assert_user_timestamps_are_aware(update_res.json())

        list_res = await client.get("/api/v1/admin/users", headers=admin_headers)
        assert list_res.status_code == 200
        _assert_user_timestamps_are_aware(list_res.json()["items"][0])

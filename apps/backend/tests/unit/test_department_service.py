"""
Unit tests for department_service — CRUD and duplicate detection.
"""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import create_department
from app.exceptions.domain import DuplicateResourceException, NotFoundException
from app.schemas.department import DepartmentCreate, DepartmentUpdate
from app.services.department_service import (
    create_department as svc_create,
    delete_department,
    get_department,
    list_departments,
    update_department,
)


class TestCreateDepartment:
    @pytest.mark.asyncio
    async def test_creates_successfully(self, session: AsyncSession):
        payload = DepartmentCreate(name="IT Office", code="IT_OFF", type="OFFICE")
        dept = await svc_create(payload, session)

        assert dept.id is not None
        assert dept.name == "IT Office"
        assert dept.code == "IT_OFF"

    @pytest.mark.asyncio
    async def test_duplicate_code_raises_409(self, session: AsyncSession):
        await create_department(session, code="DUP_CODE")

        payload = DepartmentCreate(name="Different Name", code="DUP_CODE", type="OFFICE")
        with pytest.raises(DuplicateResourceException):
            await svc_create(payload, session)


class TestListDepartments:
    @pytest.mark.asyncio
    async def test_returns_all(self, session: AsyncSession):
        await create_department(session, code="LIST_A")
        await create_department(session, name="B Dept", code="LIST_B")

        depts, total = await list_departments(session)
        codes = [d.code for d in depts]
        assert "LIST_A" in codes
        assert "LIST_B" in codes
        assert total == 2

    @pytest.mark.asyncio
    async def test_empty_returns_empty_list(self, session: AsyncSession):
        depts, total = await list_departments(session)
        assert depts == []
        assert total == 0


class TestGetDepartment:
    @pytest.mark.asyncio
    async def test_get_existing_dept(self, session: AsyncSession):
        dept = await create_department(session, code="GET_A")
        result = await get_department(dept.id, session)
        assert result.id == dept.id

    @pytest.mark.asyncio
    async def test_get_missing_dept_raises_404(self, session: AsyncSession):
        import uuid

        with pytest.raises(NotFoundException):
            await get_department(uuid.uuid4(), session)


class TestUpdateDepartment:
    @pytest.mark.asyncio
    async def test_update_name(self, session: AsyncSession):
        dept = await create_department(session, code="UPD_A")
        result = await update_department(
            dept.id, DepartmentUpdate(name="Updated Name"), session
        )
        assert result.name == "Updated Name"
        assert result.code == "UPD_A"  # unchanged


class TestDeleteDepartment:
    @pytest.mark.asyncio
    async def test_delete_existing(self, session: AsyncSession):
        dept = await create_department(session, code="DEL_A")
        await delete_department(dept.id, session)

        with pytest.raises(NotFoundException):
            await get_department(dept.id, session)

    @pytest.mark.asyncio
    async def test_delete_missing_raises_404(self, session: AsyncSession):
        import uuid

        with pytest.raises(NotFoundException):
            await delete_department(uuid.uuid4(), session)

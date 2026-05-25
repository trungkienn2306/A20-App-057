"""
Integration tests for documents listing API.
GET /api/v1/documents/grouped — staff grouped response.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from tests.conftest import (
    create_department,
    create_document,
    create_document_type,
)


class TestDocumentsListEndpoint:
    @pytest.mark.asyncio
    async def test_staff_receives_grouped_response(
        self, client: AsyncClient, staff_headers: dict, session, dept_id: uuid.UUID
    ):
        from app.models.department import Department
        from app.models.enums import DepartmentType

        dept_match = Department(
            id=dept_id, name="Staff Dept", code="STF_LST", type=DepartmentType.OFFICE
        )
        session.add(dept_match)
        await session.commit()

        dt = await create_document_type(session, dept_id)
        await create_document(session, uuid.uuid4(), dt.id, dept_id)

        res = await client.get("/api/v1/documents/grouped", headers=staff_headers)
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data, list)
        if data:
            assert "doc_type_id" in data[0]
            assert "documents" in data[0]

    @pytest.mark.asyncio
    async def test_unauthenticated_returns_401(self, client: AsyncClient):
        res = await client.get("/api/v1/documents/grouped")
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_get_document_by_id_not_found(
        self, client: AsyncClient, staff_headers: dict
    ):
        res = await client.get(
            f"/api/v1/documents/{uuid.uuid4()}", headers=staff_headers
        )
        assert res.status_code == 404

    @pytest.mark.asyncio
    async def test_student_idor_blocked(
        self, client: AsyncClient, student_headers: dict, session
    ):
        """A student cannot see another student's document."""
        dept = await create_department(session, code="IDOR_INT")
        dt = await create_document_type(session, dept.id)
        other_student_id = uuid.uuid4()
        doc = await create_document(session, other_student_id, dt.id, dept.id)

        res = await client.get(
            f"/api/v1/documents/{doc.id}", headers=student_headers
        )
        assert res.status_code == 403


class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_health_ok(self, client: AsyncClient):
        res = await client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

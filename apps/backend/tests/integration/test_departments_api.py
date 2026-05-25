"""
Integration tests for departments API endpoints.
Tests: POST, GET list, GET by id, PUT, DELETE + error cases (409, 404, 403).
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import create_department


class TestCreateDepartment:
    @pytest.mark.asyncio
    async def test_admin_can_create(self, client: AsyncClient, admin_headers: dict):
        res = await client.post(
            "/api/v1/admin/departments",
            json={"name": "Test Dept", "code": "TEST_D", "type": "OFFICE"},
            headers=admin_headers,
        )
        assert res.status_code == 201
        data = res.json()
        assert data["code"] == "TEST_D"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_staff_cannot_create(self, client: AsyncClient, staff_headers: dict):
        res = await client.post(
            "/api/v1/admin/departments",
            json={"name": "Test", "code": "TST", "type": "OFFICE"},
            headers=staff_headers,
        )
        assert res.status_code == 403

    @pytest.mark.asyncio
    async def test_unauthenticated_returns_401(self, client: AsyncClient):
        res = await client.post(
            "/api/v1/admin/departments",
            json={"name": "Test", "code": "TST", "type": "OFFICE"},
        )
        assert res.status_code == 401

    @pytest.mark.asyncio
    async def test_duplicate_code_returns_409(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        await create_department(session, code="DUP_INT")
        res = await client.post(
            "/api/v1/admin/departments",
            json={"name": "Different", "code": "DUP_INT", "type": "FACULTY"},
            headers=admin_headers,
        )
        assert res.status_code == 409
        body = res.json()
        assert body["error_code"] == "RESOURCE_DUPLICATE"

    @pytest.mark.asyncio
    async def test_invalid_code_format_returns_422(
        self, client: AsyncClient, admin_headers: dict
    ):
        res = await client.post(
            "/api/v1/admin/departments",
            json={"name": "Test", "code": "has spaces!", "type": "OFFICE"},
            headers=admin_headers,
        )
        assert res.status_code == 422


class TestListDepartments:
    @pytest.mark.asyncio
    async def test_public_list_no_auth_required(self, client: AsyncClient, session):
        await create_department(session, code="PUB_A")
        res = await client.get("/api/v1/departments")
        assert res.status_code == 200
        codes = [d["code"] for d in res.json()["items"]]
        assert "PUB_A" in codes

    @pytest.mark.asyncio
    async def test_empty_list_returns_empty_array(self, client: AsyncClient):
        res = await client.get("/api/v1/departments")
        assert res.status_code == 200
        assert res.json()["items"] == []


class TestGetDepartmentById:
    @pytest.mark.asyncio
    async def test_get_existing(self, client: AsyncClient, admin_headers: dict, session):
        dept = await create_department(session, code="GET_INT")
        res = await client.get(
            f"/api/v1/admin/departments/{dept.id}", headers=admin_headers
        )
        assert res.status_code == 200
        assert res.json()["id"] == str(dept.id)

    @pytest.mark.asyncio
    async def test_get_missing_returns_404(
        self, client: AsyncClient, admin_headers: dict
    ):
        import uuid

        res = await client.get(
            f"/api/v1/admin/departments/{uuid.uuid4()}", headers=admin_headers
        )
        assert res.status_code == 404
        assert res.json()["error_code"] == "DOC_NOT_FOUND"


class TestUpdateDepartment:
    @pytest.mark.asyncio
    async def test_admin_can_update(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        dept = await create_department(session, code="UPD_INT")
        res = await client.put(
            f"/api/v1/admin/departments/{dept.id}",
            json={"name": "Updated Name"},
            headers=admin_headers,
        )
        assert res.status_code == 200
        assert res.json()["name"] == "Updated Name"


class TestDeleteDepartment:
    @pytest.mark.asyncio
    async def test_admin_can_delete(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        dept = await create_department(session, code="DEL_INT")
        res = await client.delete(
            f"/api/v1/admin/departments/{dept.id}", headers=admin_headers
        )
        assert res.status_code == 200

    @pytest.mark.asyncio
    async def test_delete_missing_returns_404(
        self, client: AsyncClient, admin_headers: dict
    ):
        import uuid

        res = await client.delete(
            f"/api/v1/admin/departments/{uuid.uuid4()}", headers=admin_headers
        )
        assert res.status_code == 404

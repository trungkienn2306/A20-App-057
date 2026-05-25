"""
Integration tests for mock integration gateway (SIS/HRM).
GET /api/v1/integrations/mock/student-sis/{mssv}
GET /api/v1/integrations/mock/staff-hrm/{staff_id}
"""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient

from app.api.v1.integrations import get_student_sis
from app.integrations.base import IntegrationResult


class TestStudentSIS:
    @pytest.mark.asyncio
    async def test_known_mssv_returns_seeded_data(self, client: AsyncClient):
        res = await client.get("/api/v1/integrations/mock/student-sis/SV2021001")
        assert res.status_code == 200
        data = res.json()
        assert data["student_id"] == "SV2021001"
        assert data["full_name"] == "Hoàng Văn Em"
        assert data["enrollment_status"] == "ACTIVE"

    @pytest.mark.asyncio
    async def test_unknown_mssv_returns_default_stub(self, client: AsyncClient):
        res = await client.get("/api/v1/integrations/mock/student-sis/UNKNOWN999")
        assert res.status_code == 200
        data = res.json()
        assert data["student_id"] == "UNKNOWN999"
        assert data["full_name"] == "Sinh viên chưa có dữ liệu"
        assert data["gpa"] == 0.0

    @pytest.mark.asyncio
    async def test_student_with_debt_flags(self, client: AsyncClient):
        res = await client.get("/api/v1/integrations/mock/student-sis/SV2020001")
        assert res.status_code == 200
        data = res.json()
        assert data["tuition_debt"] > 0
        assert data["academic_warning"] is True
        assert data["attendance_violation"] is True

    @pytest.mark.asyncio
    async def test_raw_string_enrollment_status_serializes(self):
        from app.integrations.sis.mock_adapter import SISMockAdapter

        profile_result = await SISMockAdapter().get_student_profile("SV2021001")
        profile = replace(profile_result.data, enrollment_status="ACTIVE")
        integration = AsyncMock()
        integration.get_student_profile.return_value = IntegrationResult.ok(
            profile,
            source=profile_result.source,
        )

        response = await get_student_sis("SV2021001", integration)

        assert response.enrollment_status == "ACTIVE"


class TestStaffHRM:
    @pytest.mark.asyncio
    async def test_known_staff_id_returns_data(self, client: AsyncClient):
        res = await client.get("/api/v1/integrations/mock/staff-hrm/NV001")
        assert res.status_code == 200
        data = res.json()
        assert data["staff_id"] == "NV001"
        assert data["on_leave_today"] is False

    @pytest.mark.asyncio
    async def test_unknown_staff_returns_default(self, client: AsyncClient):
        res = await client.get("/api/v1/integrations/mock/staff-hrm/GHOST99")
        assert res.status_code == 200
        data = res.json()
        assert data["staff_id"] == "GHOST99"
        assert data["department"] == "N/A"

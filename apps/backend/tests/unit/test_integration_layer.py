"""
Unit tests for the External Integration Layer.

Tests:
- base.py: IntegrationResult factory methods, to_context_dict serialisation
- sis/mock_adapter.py: seed-aligned student lookup, unknown student fallback
- hrm/mock_adapter.py: staff lookup, unknown staff fallback
- sms/mock_adapter.py: mock SMS delivery
- service.py: enrich_student_context happy path and failure path
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.integrations.base import (
    AdapterMode,
    EnrollmentStatus,
    IntegrationResult,
    StudentSISProfile,
    StaffHRMProfile,
    SMSNotificationResult,
)
from app.integrations.sis.mock_adapter import SISMockAdapter
from app.integrations.hrm.mock_adapter import HRMMockAdapter
from app.integrations.sms.mock_adapter import SMSMockAdapter
from app.integrations.service import ExternalIntegrationService


# ── IntegrationResult ─────────────────────────────────────────────────────────


class TestIntegrationResult:
    def _make_profile(self) -> StudentSISProfile:
        return StudentSISProfile(
            student_id="SV2021001",
            full_name="Hoang Van Em",
            email="sv001@student.university.edu.vn",
            faculty="CNTT",
            major="KTPM",
            intake_year=2021,
            gpa=3.4,
            tuition_debt=0,
            attendance_violation=False,
            academic_warning=False,
            enrollment_status=EnrollmentStatus.ACTIVE,
        )

    def test_ok_result(self):
        profile = self._make_profile()
        result = IntegrationResult.ok(profile, source=AdapterMode.MOCK)
        assert result.success is True
        assert result.data is profile
        assert result.error is None
        assert result.source == AdapterMode.MOCK
        assert result.cached is False

    def test_ok_result_cached(self):
        profile = self._make_profile()
        result = IntegrationResult.ok(profile, source=AdapterMode.MOCK, cached=True)
        assert result.cached is True

    def test_fail_result(self):
        result: IntegrationResult[StudentSISProfile] = IntegrationResult.fail(
            "connection timeout", source=AdapterMode.REAL
        )
        assert result.success is False
        assert result.data is None
        assert result.error == "connection timeout"
        assert result.source == AdapterMode.REAL

    def test_to_context_dict_success(self):
        profile = self._make_profile()
        result = IntegrationResult.ok(profile, source=AdapterMode.MOCK)
        ctx = result.to_context_dict()
        assert ctx["student_id"] == "SV2021001"
        assert ctx["gpa"] == 3.4
        assert "sis_error" not in ctx

    def test_to_context_dict_failure(self):
        result: IntegrationResult[StudentSISProfile] = IntegrationResult.fail(
            "unavailable", source=AdapterMode.MOCK
        )
        ctx = result.to_context_dict()
        assert "sis_error" in ctx
        assert ctx["sis_error"] == "unavailable"


# ── SIS Mock Adapter ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestSISMockAdapter:
    async def test_seed_student_sv2021001(self):
        """SV2021001 must match seed_data.py: Hoàng Văn Em."""
        adapter = SISMockAdapter()
        result = await adapter.get_student_profile("SV2021001")
        assert result.success is True
        assert result.data is not None
        assert result.data.student_id == "SV2021001"
        assert result.data.gpa == 3.4
        assert result.data.tuition_debt == 0
        assert result.data.attendance_violation is False
        assert result.data.enrollment_status == EnrollmentStatus.ACTIVE
        assert result.source == AdapterMode.MOCK

    async def test_seed_student_sv2021002(self):
        """SV2021002 must match seed_data.py: Nguyễn Thị Phương."""
        adapter = SISMockAdapter()
        result = await adapter.get_student_profile("SV2021002")
        assert result.success is True
        assert result.data is not None
        assert result.data.student_id == "SV2021002"
        assert result.data.gpa == 3.1

    async def test_unknown_student_returns_default(self):
        """Unknown student_id returns success=True with a minimal profile."""
        adapter = SISMockAdapter()
        result = await adapter.get_student_profile("UNKNOWN-9999")
        assert result.success is True
        assert result.data is not None
        assert result.data.student_id == "UNKNOWN-9999"
        assert result.data.gpa == 0.0
        assert result.data.enrollment_status == EnrollmentStatus.ACTIVE

    async def test_mode_is_mock(self):
        adapter = SISMockAdapter()
        assert adapter.mode == AdapterMode.MOCK


# ── HRM Mock Adapter ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestHRMMockAdapter:
    async def test_known_staff_nv001(self):
        adapter = HRMMockAdapter()
        result = await adapter.get_staff_profile("NV001")
        assert result.success is True
        assert result.data is not None
        assert result.data.staff_id == "NV001"
        assert result.data.leave_days_remaining == 12
        assert result.data.on_leave_today is False

    async def test_unknown_staff_returns_default(self):
        adapter = HRMMockAdapter()
        result = await adapter.get_staff_profile("NV999")
        assert result.success is True
        assert result.data is not None
        assert result.data.staff_id == "NV999"
        assert result.data.leave_days_remaining == 0

    async def test_mode_is_mock(self):
        adapter = HRMMockAdapter()
        assert adapter.mode == AdapterMode.MOCK


# ── SMS Mock Adapter ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestSMSMockAdapter:
    async def test_sends_successfully(self):
        adapter = SMSMockAdapter()
        result = await adapter.send_notification("0901234501", "Test message")
        assert result.success is True
        assert result.data is not None
        assert result.data.delivered is True
        assert result.data.recipient == "0901234501"
        assert result.data.message_preview == "Test message"[:40]

    async def test_mode_is_mock(self):
        adapter = SMSMockAdapter()
        assert adapter.mode == AdapterMode.MOCK


# ── ExternalIntegrationService ────────────────────────────────────────────────


@pytest.mark.asyncio
class TestExternalIntegrationService:
    def _make_service(
        self,
        sis_result: IntegrationResult | None = None,
        cache_hit: dict | None = None,
    ) -> ExternalIntegrationService:
        """Build service with mocked factory and cache."""
        # Factory
        mock_sis = AsyncMock()
        mock_sis.mode = AdapterMode.MOCK
        if sis_result is None:
            profile = StudentSISProfile(
                student_id="SV2021001",
                full_name="Hoang Van Em",
                email="sv001@university.edu.vn",
                faculty="CNTT",
                major="KTPM",
                intake_year=2021,
                gpa=3.4,
                tuition_debt=0,
                attendance_violation=False,
                academic_warning=False,
                enrollment_status=EnrollmentStatus.ACTIVE,
            )
            mock_sis.get_student_profile = AsyncMock(
                return_value=IntegrationResult.ok(profile, source=AdapterMode.MOCK)
            )
        else:
            mock_sis.get_student_profile = AsyncMock(return_value=sis_result)

        mock_factory = MagicMock()
        mock_factory.get_sis_adapter.return_value = mock_sis

        # Cache
        mock_cache = MagicMock()
        mock_cache.get = AsyncMock(return_value=cache_hit)
        mock_cache.set = AsyncMock()

        return ExternalIntegrationService(factory=mock_factory, cache=mock_cache)

    async def test_enrich_student_context_success(self):
        service = self._make_service()
        ctx = await service.enrich_student_context("SV2021001")
        assert ctx["student_id"] == "SV2021001"
        assert ctx["gpa"] == 3.4
        assert "sis_error" not in ctx

    async def test_enrich_student_context_uses_cache(self):
        """When cache has data, adapter must NOT be called."""
        cached_data = {
            "student_id": "SV2021001",
            "full_name": "Hoang Van Em",
            "email": "sv001@university.edu.vn",
            "faculty": "CNTT",
            "major": "KTPM",
            "intake_year": 2021,
            "gpa": 3.4,
            "tuition_debt": 0,
            "attendance_violation": False,
            "academic_warning": False,
            "enrollment_status": "ACTIVE",
            "phone": "",
            "extra": {},
        }
        service = self._make_service(cache_hit=cached_data)
        # The factory's sis adapter get_student_profile should not be called
        ctx = await service.enrich_student_context("SV2021001")
        assert ctx["student_id"] == "SV2021001"
        service._factory.get_sis_adapter.return_value.get_student_profile.assert_not_called()

    async def test_enrich_student_context_sis_error_non_blocking(self):
        """SIS failures must return a sis_error dict, never raise."""
        fail_result: IntegrationResult[StudentSISProfile] = IntegrationResult.fail(
            "connection refused", source=AdapterMode.MOCK
        )
        service = self._make_service(sis_result=fail_result)
        ctx = await service.enrich_student_context("SV2021001")
        assert "sis_error" in ctx
        assert "connection refused" in ctx["sis_error"]

    async def test_enrich_student_context_adapter_exception_non_blocking(self):
        """Unhandled adapter exceptions must be caught and returned as sis_error."""
        mock_sis = AsyncMock()
        mock_sis.mode = AdapterMode.MOCK
        mock_sis.get_student_profile = AsyncMock(side_effect=RuntimeError("boom"))

        mock_factory = MagicMock()
        mock_factory.get_sis_adapter.return_value = mock_sis

        mock_cache = MagicMock()
        mock_cache.get = AsyncMock(return_value=None)
        mock_cache.set = AsyncMock()

        service = ExternalIntegrationService(factory=mock_factory, cache=mock_cache)
        ctx = await service.enrich_student_context("SV2021001")
        assert "sis_error" in ctx
        assert "boom" in ctx["sis_error"]

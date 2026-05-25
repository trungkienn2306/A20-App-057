"""
Integration Gateway API — SIS and HRM endpoints backed by adapter layer.

Adapters default to mock mode (SIS_ADAPTER=mock, HRM_ADAPTER=mock).
Switch to real adapters by setting the env vars without any code changes.

SRS reference: F12, AI-CONTEXT-01
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Path

from app.integrations.depends import get_integration_service
from app.integrations.service import ExternalIntegrationService
from app.schemas.integrations import HRMStaffResponse, SISStudentResponse

router = APIRouter(prefix="/integrations/mock")


def _enum_value(value: object) -> str:
    return str(value.value if hasattr(value, "value") else value)


# ── SIS — Student Information System ─────────────────────────────────────────


@router.get(
    "/student-sis/{student_id}",
    response_model=SISStudentResponse,
    summary="Fetch student SIS profile via adapter",
    tags=["Integrations — Mock"],
)
async def get_student_sis(
    student_id: str = Path(description="Student ID, e.g. SV2021001"),
    integration: ExternalIntegrationService = Depends(get_integration_service),
) -> SISStudentResponse:
    """
    Return student academic context from SIS adapter.

    In mock mode: reads from mock_data/students.json (seed-aligned).
    In real mode: calls the university SIS REST API.
    Called by AI Worker during document analysis (AI-CONTEXT-01).
    """
    result = await integration.get_student_profile(student_id)

    if not result.success or result.data is None:
        # Return a minimal default rather than raising 404 — keeps AI Worker resilient
        return SISStudentResponse(
            student_id=student_id,
            full_name="Sinh viên chưa có dữ liệu",
            email="",
            faculty="N/A",
            major="N/A",
            intake_year=0,
            gpa=0.0,
            tuition_debt=0,
            attendance_violation=False,
            academic_warning=False,
            enrollment_status="ACTIVE",
            phone="",
            source=result.source.value,
            cached=result.cached,
        )

    data = result.data
    return SISStudentResponse(
        student_id=data.student_id,
        full_name=data.full_name,
        email=data.email,
        faculty=data.faculty,
        major=data.major,
        intake_year=data.intake_year,
        gpa=data.gpa,
        tuition_debt=data.tuition_debt,
        attendance_violation=data.attendance_violation,
        academic_warning=data.academic_warning,
        enrollment_status=_enum_value(data.enrollment_status),
        phone=data.phone,
        source=result.source.value,
        cached=result.cached,
    )


# ── HRM — Human Resource Management ──────────────────────────────────────────


@router.get(
    "/staff-hrm/{staff_id}",
    response_model=HRMStaffResponse,
    summary="Fetch staff HRM profile via adapter",
    tags=["Integrations — Mock"],
)
async def get_staff_hrm(
    staff_id: str = Path(description="Staff ID, e.g. NV001"),
    integration: ExternalIntegrationService = Depends(get_integration_service),
) -> HRMStaffResponse:
    """
    Return staff availability context from HRM adapter.

    In mock mode: reads from mock_data/staff.json.
    In real mode: calls the university HRM REST API.
    """
    result = await integration.get_staff_profile(staff_id)

    if not result.success or result.data is None:
        return HRMStaffResponse(
            staff_id=staff_id,
            full_name="Nhân viên chưa có dữ liệu",
            email="",
            department="N/A",
            position="N/A",
            leave_days_remaining=0,
            on_leave_today=False,
            source=result.source.value,
            cached=result.cached,
        )

    data = result.data
    return HRMStaffResponse(
        staff_id=data.staff_id,
        full_name=data.full_name,
        email=data.email,
        department=data.department,
        position=data.position,
        leave_days_remaining=data.leave_days_remaining,
        on_leave_today=data.on_leave_today,
        source=result.source.value,
        cached=result.cached,
    )

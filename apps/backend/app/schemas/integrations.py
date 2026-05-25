"""
Pydantic response schemas for the Integration Gateway API.

These schemas extend the base dataclasses with API-specific fields
(source, cached) for observability without changing the adapter contracts.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class SISStudentResponse(BaseModel):
    """API response for GET /integrations/mock/student-sis/{student_id}."""

    student_id: str
    full_name: str
    email: str
    faculty: str
    major: str
    intake_year: int
    gpa: float
    tuition_debt: int = Field(description="Outstanding tuition in VND; 0 = no debt")
    attendance_violation: bool
    academic_warning: bool
    enrollment_status: str = Field(description="ACTIVE | SUSPENDED | GRADUATED | DEFERRED")
    phone: str = ""

    # Observability — tells callers which adapter and whether data came from cache
    source: str = Field(default="mock", description="Adapter source: mock | real")
    cached: bool = Field(default=False, description="True if response came from Redis cache")


class HRMStaffResponse(BaseModel):
    """API response for GET /integrations/mock/staff-hrm/{staff_id}."""

    staff_id: str
    full_name: str
    email: str
    department: str
    position: str
    leave_days_remaining: int
    on_leave_today: bool

    source: str = Field(default="mock", description="Adapter source: mock | real")
    cached: bool = Field(default=False, description="True if response came from Redis cache")


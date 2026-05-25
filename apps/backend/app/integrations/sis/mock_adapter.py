"""
SIS Mock Adapter — reads from mock_data/students.json.

Student IDs are aligned with scripts/seed_data.py:
    SV2021001 → Hoàng Văn Em
    SV2021002 → Nguyễn Thị Phương

On a miss (unknown student_id), returns a minimal ACTIVE profile so that
document submission is never blocked by a missing fixture.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from app.integrations.base import (
    AdapterMode,
    EnrollmentStatus,
    IntegrationResult,
    StudentSISProfile,
)

logger = logging.getLogger(__name__)

_MOCK_DATA_PATH = Path(__file__).parent.parent / "mock_data" / "students.json"


def _load_students() -> dict[str, dict[str, Any]]:
    """Load mock student data keyed by student_id.  Called once at import time."""
    try:
        raw = json.loads(_MOCK_DATA_PATH.read_text(encoding="utf-8"))
        return {s["student_id"]: s for s in raw.get("students", [])}
    except Exception as exc:
        logger.error("Failed to load mock student data: %s", exc)
        return {}


_STUDENTS: dict[str, dict[str, Any]] = _load_students()


class SISMockAdapter:
    """
    Mock SIS adapter — returns data from students.json fixture.

    Implements SISAdapterProtocol (structural typing — no explicit inheritance
    needed because Python Protocols use structural subtyping).
    """

    @property
    def mode(self) -> AdapterMode:
        return AdapterMode.MOCK

    async def get_student_profile(
        self, student_id: str
    ) -> IntegrationResult[StudentSISProfile]:
        data = _STUDENTS.get(student_id)

        if data is None:
            logger.debug("SIS mock: student_id=%s not found, returning default", student_id)
            profile = StudentSISProfile(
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
                enrollment_status=EnrollmentStatus.ACTIVE,
            )
            return IntegrationResult.ok(profile, source=AdapterMode.MOCK)

        profile = StudentSISProfile(
            student_id=data["student_id"],
            full_name=data["full_name"],
            email=data.get("email", ""),
            faculty=data["faculty"],
            major=data["major"],
            intake_year=data.get("intake_year", 0),
            gpa=data["gpa"],
            tuition_debt=data["tuition_debt"],
            attendance_violation=data["attendance_violation"],
            academic_warning=data["academic_warning"],
            enrollment_status=EnrollmentStatus(data["enrollment_status"]),
            phone=data.get("phone", ""),
        )
        return IntegrationResult.ok(profile, source=AdapterMode.MOCK)

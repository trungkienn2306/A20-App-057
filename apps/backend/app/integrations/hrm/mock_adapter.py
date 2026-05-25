"""
HRM Mock Adapter — reads from mock_data/staff.json.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from app.integrations.base import (
    AdapterMode,
    IntegrationResult,
    StaffHRMProfile,
)

logger = logging.getLogger(__name__)

_MOCK_DATA_PATH = Path(__file__).parent.parent / "mock_data" / "staff.json"


def _load_staff() -> dict[str, dict[str, Any]]:
    try:
        raw = json.loads(_MOCK_DATA_PATH.read_text(encoding="utf-8"))
        return {s["staff_id"]: s for s in raw.get("staff", [])}
    except Exception as exc:
        logger.error("Failed to load mock staff data: %s", exc)
        return {}


_STAFF: dict[str, dict[str, Any]] = _load_staff()


class HRMMockAdapter:
    """Mock HRM adapter — returns data from staff.json fixture."""

    @property
    def mode(self) -> AdapterMode:
        return AdapterMode.MOCK

    async def get_staff_profile(
        self, staff_id: str
    ) -> IntegrationResult[StaffHRMProfile]:
        data = _STAFF.get(staff_id)

        if data is None:
            profile = StaffHRMProfile(
                staff_id=staff_id,
                full_name="Nhân viên chưa có dữ liệu",
                email="",
                department="N/A",
                position="N/A",
                leave_days_remaining=0,
                on_leave_today=False,
            )
            return IntegrationResult.ok(profile, source=AdapterMode.MOCK)

        profile = StaffHRMProfile(
            staff_id=data["staff_id"],
            full_name=data["full_name"],
            email=data.get("email", ""),
            department=data["department"],
            position=data["position"],
            leave_days_remaining=data["leave_days_remaining"],
            on_leave_today=data["on_leave_today"],
        )
        return IntegrationResult.ok(profile, source=AdapterMode.MOCK)

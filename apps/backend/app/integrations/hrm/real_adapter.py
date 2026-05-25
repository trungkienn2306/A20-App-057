"""HRM Real Adapter — stub for future implementation."""
from __future__ import annotations

from app.integrations.base import AdapterMode, IntegrationResult, StaffHRMProfile


class HRMRealAdapter:
    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url
        self._api_key = api_key

    @property
    def mode(self) -> AdapterMode:
        return AdapterMode.REAL

    async def get_staff_profile(
        self, staff_id: str
    ) -> IntegrationResult[StaffHRMProfile]:
        raise NotImplementedError(
            "HRMRealAdapter.get_staff_profile is not yet implemented. "
            "Set HRM_ADAPTER=mock or implement this method."
        )

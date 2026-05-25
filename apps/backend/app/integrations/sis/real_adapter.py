"""
SIS Real Adapter — stub for future production implementation.

To activate:
    1. Set SIS_ADAPTER=real in your .env
    2. Set SIS_BASE_URL and SIS_API_KEY
    3. Replace NotImplementedError with real HTTP calls (httpx recommended)

Authentication pattern expected by the university SIS:
    GET {base_url}/students/{student_id}
    Authorization: Bearer {api_key}
"""
from __future__ import annotations

import logging

from app.integrations.base import AdapterMode, IntegrationResult, StudentSISProfile

logger = logging.getLogger(__name__)


class SISRealAdapter:
    """
    Real SIS adapter — calls the university Student Information System API.

    Not yet implemented.  Raises NotImplementedError to give a clear signal
    if SIS_ADAPTER=real is set without completing this implementation.
    """

    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url
        self._api_key = api_key

    @property
    def mode(self) -> AdapterMode:
        return AdapterMode.REAL

    async def get_student_profile(
        self, student_id: str
    ) -> IntegrationResult[StudentSISProfile]:
        raise NotImplementedError(
            "SISRealAdapter.get_student_profile is not yet implemented. "
            "Set SIS_ADAPTER=mock or implement this method with real HTTP calls."
        )

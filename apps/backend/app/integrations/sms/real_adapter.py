"""SMS Real Adapter — stub for future implementation."""
from __future__ import annotations

from app.integrations.base import AdapterMode, IntegrationResult, SMSNotificationResult


class SMSRealAdapter:
    def __init__(self, api_key: str, sender_id: str) -> None:
        self._api_key = api_key
        self._sender_id = sender_id

    @property
    def mode(self) -> AdapterMode:
        return AdapterMode.REAL

    async def send_notification(
        self, phone: str, message: str
    ) -> IntegrationResult[SMSNotificationResult]:
        raise NotImplementedError(
            "SMSRealAdapter.send_notification is not yet implemented. "
            "Set SMS_ADAPTER=mock or implement this method."
        )

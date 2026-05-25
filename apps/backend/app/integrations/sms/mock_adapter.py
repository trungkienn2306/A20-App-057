"""
SMS Mock Adapter — simulates message dispatch without real API calls.
"""
from __future__ import annotations

import logging

from app.integrations.base import (
    AdapterMode,
    IntegrationResult,
    SMSNotificationResult,
)

logger = logging.getLogger(__name__)


class SMSMockAdapter:
    """Mock SMS adapter — logs the message and returns delivered=True."""

    @property
    def mode(self) -> AdapterMode:
        return AdapterMode.MOCK

    async def send_notification(
        self, phone: str, message: str
    ) -> IntegrationResult[SMSNotificationResult]:
        logger.info("[SMS MOCK] To=%s | Message=%.80s...", phone, message)
        result = SMSNotificationResult(
            recipient=phone,
            message_preview=message[:40],
            delivered=True,
            provider_ref="MOCK-REF-000",
        )
        return IntegrationResult.ok(result, source=AdapterMode.MOCK)

"""
ExternalIntegrationService — orchestrates all external adapter calls.

This is the single entry point used by document_service.py and API endpoints.
All upstream errors are caught here so callers never need to handle adapter
exceptions directly.

Design invariant:
    SIS / HRM failures MUST NOT block document submission.
    On error, return IntegrationResult.fail(...) and let the caller decide
    whether to store the partial context or skip silently.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any

from app.integrations.base import (
    IntegrationResult,
    StudentSISProfile,
    StaffHRMProfile,
    SMSNotificationResult,
)
from app.integrations.cache import IntegrationCache
from app.integrations.factory import AdapterFactory

logger = logging.getLogger(__name__)

# Cache TTLs (seconds) — tuned per data-freshness requirements
_SIS_TTL = 600      # 10 min — student academic status rarely changes mid-day
_HRM_TTL = 1800     # 30 min — staff schedule is checked less frequently


class ExternalIntegrationService:
    """
    Orchestrator for all external integration calls.

    Responsibilities:
    - Cache-aside pattern: check Redis first, populate on miss.
    - Uniform error wrapping: adapter exceptions → IntegrationResult.fail().
    - Context enrichment: build external_context dict for Document JSONB field.

    Instantiate once per request (via FastAPI Depends) or directly in services.
    """

    def __init__(self, factory: AdapterFactory, cache: IntegrationCache) -> None:
        self._factory = factory
        self._cache = cache

    # ── SIS ───────────────────────────────────────────────────────────────────

    async def get_student_profile(
        self, student_id: str
    ) -> IntegrationResult[StudentSISProfile]:
        """
        Fetch student profile from SIS (with Redis cache).

        Never raises — all errors are returned as IntegrationResult.fail().
        """
        adapter = self._factory.get_sis_adapter()
        mode = adapter.mode.value

        # 1. Cache check
        cached = await self._cache.get("sis", mode, "student", student_id)
        if cached is not None:
            try:
                profile = StudentSISProfile(**cached)
                return IntegrationResult.ok(profile, source=adapter.mode, cached=True)
            except Exception:
                pass  # Stale / incompatible schema — fall through to adapter

        # 2. Adapter call
        try:
            result = await adapter.get_student_profile(student_id)
        except Exception as exc:
            logger.error("SIS adapter error for %s: %s", student_id, exc)
            return IntegrationResult.fail(str(exc), source=adapter.mode)

        # 3. Cache on success
        if result.success and result.data is not None:
            value = dataclasses.asdict(result.data)
            await self._cache.set("sis", mode, "student", student_id, value, _SIS_TTL)

        return result

    # ── HRM ───────────────────────────────────────────────────────────────────

    async def get_staff_profile(
        self, staff_id: str
    ) -> IntegrationResult[StaffHRMProfile]:
        """Fetch staff profile from HRM (with Redis cache)."""
        adapter = self._factory.get_hrm_adapter()
        mode = adapter.mode.value
        cached = await self._cache.get("hrm", mode, "staff", staff_id)
        if cached is not None:
            try:
                profile = StaffHRMProfile(**cached)
                return IntegrationResult.ok(profile, source=adapter.mode, cached=True)
            except Exception:
                pass

        try:
            result = await adapter.get_staff_profile(staff_id)
        except Exception as exc:
            logger.error("HRM adapter error for %s: %s", staff_id, exc)
            return IntegrationResult.fail(str(exc), source=adapter.mode)

        if result.success and result.data is not None:
            value = dataclasses.asdict(result.data)
            await self._cache.set("hrm", mode, "staff", staff_id, value, _HRM_TTL)

        return result

    # ── SMS ───────────────────────────────────────────────────────────────────

    async def send_sms(
        self, phone: str, message: str
    ) -> IntegrationResult[SMSNotificationResult]:
        """Send an SMS notification (never cached — fire-and-forget)."""
        adapter = self._factory.get_sms_adapter()
        try:
            return await adapter.send_notification(phone, message)
        except Exception as exc:
            logger.error("SMS adapter error to %s: %s", phone, exc)
            return IntegrationResult.fail(str(exc), source=adapter.mode)

    # ── Document enrichment ────────────────────────────────────────────────────

    async def enrich_student_context(self, student_id: str) -> dict[str, Any]:
        """
        Build the external_context payload stored in Document.external_context.

        Always returns a dict — never raises.  On SIS failure the dict contains
        {"sis_error": "<reason>"} so staff can see that enrichment was attempted.
        """
        result = await self.get_student_profile(student_id)
        return result.to_context_dict()

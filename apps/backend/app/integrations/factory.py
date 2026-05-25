"""
AdapterFactory — selects mock vs real adapter based on Settings.

Each external system has a mode env var:
    SIS_ADAPTER=mock   (default)   → SISMockAdapter
    SIS_ADAPTER=real               → SISRealAdapter
    HRM_ADAPTER=mock   (default)   → HRMMockAdapter
    SMS_ADAPTER=mock   (default)   → SMSMockAdapter

To swap to real: set the env var to "real" and supply credentials.
No code changes needed — only environment configuration.
"""
from __future__ import annotations

import logging

from app.core.config import Settings
from app.integrations.base import (
    AdapterMode,
    HRMAdapterProtocol,
    SISAdapterProtocol,
    SMSAdapterProtocol,
)

logger = logging.getLogger(__name__)


class AdapterFactory:
    """
    Creates adapter instances based on settings.

    Usage:
        factory = AdapterFactory(settings)
        sis = factory.get_sis_adapter()
        hrm = factory.get_hrm_adapter()
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @classmethod
    def validate_settings(cls, settings: Settings) -> None:
        """
        Fail fast when unsupported adapter modes are configured.

        Real adapters are currently stubs and must not run in production paths,
        otherwise runtime requests can degrade into unclear failures.
        """
        unsupported_reals: list[str] = []
        if AdapterMode(settings.sis_adapter) == AdapterMode.REAL:
            unsupported_reals.append("SIS_ADAPTER=real")
        if AdapterMode(settings.hrm_adapter) == AdapterMode.REAL:
            unsupported_reals.append("HRM_ADAPTER=real")
        if AdapterMode(settings.sms_adapter) == AdapterMode.REAL:
            unsupported_reals.append("SMS_ADAPTER=real")

        if unsupported_reals:
            joined = ", ".join(unsupported_reals)
            raise RuntimeError(
                "Unsupported integration adapter mode configured: "
                f"{joined}. Real adapters are not implemented yet. "
                "Use *_ADAPTER=mock until real adapters are implemented."
            )

    # ── SIS ───────────────────────────────────────────────────────────────────

    def get_sis_adapter(self) -> SISAdapterProtocol:
        mode = AdapterMode(self._settings.sis_adapter)
        if mode == AdapterMode.REAL:
            from app.integrations.sis.real_adapter import SISRealAdapter
            logger.info("SIS adapter: REAL (%s)", self._settings.sis_base_url)
            return SISRealAdapter(
                base_url=self._settings.sis_base_url,
                api_key=self._settings.sis_api_key,
            )
        from app.integrations.sis.mock_adapter import SISMockAdapter
        logger.debug("SIS adapter: MOCK")
        return SISMockAdapter()

    # ── HRM ───────────────────────────────────────────────────────────────────

    def get_hrm_adapter(self) -> HRMAdapterProtocol:
        mode = AdapterMode(self._settings.hrm_adapter)
        if mode == AdapterMode.REAL:
            from app.integrations.hrm.real_adapter import HRMRealAdapter
            logger.info("HRM adapter: REAL (%s)", self._settings.hrm_base_url)
            return HRMRealAdapter(
                base_url=self._settings.hrm_base_url,
                api_key=self._settings.hrm_api_key,
            )
        from app.integrations.hrm.mock_adapter import HRMMockAdapter
        logger.debug("HRM adapter: MOCK")
        return HRMMockAdapter()

    # ── SMS ───────────────────────────────────────────────────────────────────

    def get_sms_adapter(self) -> SMSAdapterProtocol:
        mode = AdapterMode(self._settings.sms_adapter)
        if mode == AdapterMode.REAL:
            from app.integrations.sms.real_adapter import SMSRealAdapter
            logger.info("SMS adapter: REAL")
            return SMSRealAdapter(
                api_key=self._settings.sms_api_key,
                sender_id=self._settings.sms_sender_id,
            )
        from app.integrations.sms.mock_adapter import SMSMockAdapter
        logger.debug("SMS adapter: MOCK")
        return SMSMockAdapter()

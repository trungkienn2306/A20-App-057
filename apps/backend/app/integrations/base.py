"""
Shared base types for the External Integration Layer.

Defines Protocols (structural typing) and data transfer objects used across
all adapter implementations (SIS, HRM, SMS, CRM).

Adding a new adapter:
    1. Define a dataclass for the response (e.g. CRMProfile).
    2. Define a Protocol with `get_<entity>` method.
    3. Create concrete mock + real adapters in a new sub-package.
    4. Register in factory.py and service.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generic, Protocol, TypeVar

# ── Enumerations ──────────────────────────────────────────────────────────────


class AdapterMode(str, Enum):
    """Whether the adapter returns mock data or calls the real external API."""

    MOCK = "mock"
    REAL = "real"


class EnrollmentStatus(str, Enum):
    """Student enrollment state as reported by the SIS."""

    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    GRADUATED = "GRADUATED"
    DEFERRED = "DEFERRED"


# ── Generic result wrapper ─────────────────────────────────────────────────────

T = TypeVar("T")


@dataclass
class IntegrationResult(Generic[T]):
    """
    Wrapper for all adapter responses.

    Fields:
        success  — True when external data was retrieved without error.
        data     — The parsed response object; None on failure.
        error    — Human-readable error string; None on success.
        source   — Adapter that produced this result ("mock" | "real").
        cached   — True when the value came from Redis, not the upstream API.
    """

    success: bool
    data: T | None
    error: str | None = None
    source: AdapterMode = AdapterMode.MOCK
    cached: bool = False

    @classmethod
    def ok(cls, data: T, source: AdapterMode, cached: bool = False) -> "IntegrationResult[T]":
        return cls(success=True, data=data, source=source, cached=cached)

    @classmethod
    def fail(cls, error: str, source: AdapterMode) -> "IntegrationResult[T]":
        return cls(success=False, data=None, error=error, source=source)

    def to_context_dict(self) -> dict[str, Any]:
        """Serialise for storage in Document.external_context (JSONB)."""
        if not self.success or self.data is None:
            return {"sis_error": self.error or "unavailable"}
        from dataclasses import asdict
        return asdict(self.data)


# ── SIS Protocol ──────────────────────────────────────────────────────────────


@dataclass
class StudentSISProfile:
    """
    Student data returned by the Student Information System.

    All fields mirror the existing SIS mock response schema so that the API
    contract remains stable when switching from mock → real adapter.
    """

    student_id: str
    full_name: str
    email: str
    faculty: str
    major: str
    intake_year: int
    gpa: float
    tuition_debt: int            # VND; 0 means no outstanding debt
    attendance_violation: bool
    academic_warning: bool
    enrollment_status: EnrollmentStatus
    phone: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class SISAdapterProtocol(Protocol):
    """Structural protocol every SIS adapter must satisfy."""

    async def get_student_profile(
        self, student_id: str
    ) -> IntegrationResult[StudentSISProfile]: ...

    @property
    def mode(self) -> AdapterMode: ...


# ── HRM Protocol ──────────────────────────────────────────────────────────────


@dataclass
class StaffHRMProfile:
    """Staff data returned by the Human Resource Management system."""

    staff_id: str
    full_name: str
    email: str
    department: str
    position: str
    leave_days_remaining: int
    on_leave_today: bool
    extra: dict[str, Any] = field(default_factory=dict)


class HRMAdapterProtocol(Protocol):
    """Structural protocol every HRM adapter must satisfy."""

    async def get_staff_profile(
        self, staff_id: str
    ) -> IntegrationResult[StaffHRMProfile]: ...

    @property
    def mode(self) -> AdapterMode: ...


# ── SMS Protocol ──────────────────────────────────────────────────────────────


@dataclass
class SMSNotificationResult:
    """Confirmation of an SMS dispatch attempt."""

    recipient: str
    message_preview: str        # First 40 chars of the message body
    delivered: bool
    provider_ref: str = ""      # Provider-assigned message ID


class SMSAdapterProtocol(Protocol):
    """Structural protocol every SMS adapter must satisfy."""

    async def send_notification(
        self, phone: str, message: str
    ) -> IntegrationResult[SMSNotificationResult]: ...

    @property
    def mode(self) -> AdapterMode: ...

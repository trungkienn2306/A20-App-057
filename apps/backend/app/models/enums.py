"""
Shared enums used across multiple models.
Defined centrally to avoid circular imports.
"""

from enum import Enum


class DepartmentType(str, Enum):
    OFFICE = "OFFICE"    # Phòng chức năng
    FACULTY = "FACULTY"  # Khoa / Trường


class UserRole(str, Enum):
    STUDENT = "STUDENT"
    STAFF = "STAFF"
    APPROVER = "APPROVER"
    ADMIN = "ADMIN"


class UserStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    LOCKED = "LOCKED"


class DocumentStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    PENDING_AI = "PENDING_AI"
    ROUTED_STEP_0 = "ROUTED_STEP_0"
    ROUTED_STEP_1 = "ROUTED_STEP_1"
    ROUTED_STEP_2 = "ROUTED_STEP_2"
    ROUTED_STEP_3 = "ROUTED_STEP_3"
    ROUTED_STEP_4 = "ROUTED_STEP_4"
    ROUTED_STEP_5 = "ROUTED_STEP_5"
    ROUTED_STEP_6 = "ROUTED_STEP_6"
    ROUTED_STEP_7 = "ROUTED_STEP_7"
    ROUTED_STEP_8 = "ROUTED_STEP_8"
    ROUTED_STEP_9 = "ROUTED_STEP_9"
    PROCESSING = "PROCESSING"
    NEEDS_UPDATE = "NEEDS_UPDATE"
    REJECTED = "REJECTED"
    APPROVED_FINAL = "APPROVED_FINAL"
    INVALID_IMAGE_REJECTED = "INVALID_IMAGE_REJECTED"
    PENDING_REVIEW_MANUAL = "PENDING_REVIEW_MANUAL"


class SubmissionType(str, Enum):
    """Determines which submission pipeline the document follows."""
    SCAN = "SCAN"      # Upload image/PDF only → AI Worker
    EFORM = "EFORM"    # Dynamic form only → auto-route
    FULL = "FULL"      # Form + image → AI Worker + form validation


class ApprovalAction(str, Enum):
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    APPROVED = "APPROVED"
    REQUEST_REVISION = "REQUEST_REVISION"
    TRANSFERRED = "TRANSFERRED"

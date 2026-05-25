"""
Models package.

Import all models here so Alembic can discover them via metadata.
"""

from app.models.enums import (
    ApprovalAction,
    DepartmentType,
    DocumentStatus,
    SubmissionType,
    UserRole,
    UserStatus,
)
from app.models.approval import Approval
from app.models.department import Department
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.user import User
from app.models.notification import Notification

__all__ = [
    "Approval",
    "Department",
    "Document",
    "DocumentType",
    "Notification",
    "User",
    "ApprovalAction",
    "DepartmentType",
    "DocumentStatus",
    "SubmissionType",
    "UserRole",
    "UserStatus",
]

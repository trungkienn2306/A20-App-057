"""
Notification schemas — Phase 2 (mock endpoints, no DB persistence).
"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel


class NotificationType(str, Enum):
    DOCUMENT_STATUS = "DOCUMENT_STATUS"
    DOCUMENT_APPROVED = "DOCUMENT_APPROVED"
    DOCUMENT_REJECTED = "DOCUMENT_REJECTED"
    NEEDS_UPDATE = "NEEDS_UPDATE"
    SYSTEM = "SYSTEM"


class NotificationItem(BaseModel):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    is_read: bool
    created_at: datetime
    doc_id: Optional[uuid.UUID] = None

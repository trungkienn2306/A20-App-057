"""
Approval SQLModel — audit trail for every document state transition.

Every action (APPROVE, REJECT, REQUEST_REVISION, etc.) writes a row here.
This provides a full, immutable history for compliance and traceability.

Ground Truth §4.1 Rule 4: IMMUTABLE — never update or delete rows.
Enhanced with step_index, dept_id, previous_status, new_status per Ground Truth §2.5.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel

from app.core.datetime_utils import utc_now
from app.models.enums import ApprovalAction


class Approval(SQLModel, table=True):
    __tablename__ = "approvals"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )
    document_id: uuid.UUID = Field(
        foreign_key="documents.id",
        nullable=False,
        index=True,
    )
    # FK to users — who performed the action
    actor_id: uuid.UUID = Field(
        foreign_key="users.id",
        nullable=False,
    )
    action: ApprovalAction = Field(nullable=False)

    # ── Enhanced audit columns (Ground Truth §2.5) ─────────────────────────────
    step_index: int = Field(default=0, nullable=False)
    dept_id: Optional[uuid.UUID] = Field(
        default=None,
        foreign_key="departments.id",
        nullable=True,
    )
    previous_status: str = Field(default="", max_length=30, nullable=False)
    new_status: str = Field(default="", max_length=30, nullable=False)

    # Mandatory when action is REJECTED or REQUEST_REVISION
    comment: Optional[str] = Field(default=None, nullable=True)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )

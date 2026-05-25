"""Notification SQLModel — DB-backed notifications for students."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, DateTime, String
from sqlmodel import Field, SQLModel

from app.core.datetime_utils import utc_now
from app.schemas.notification import NotificationType


class Notification(SQLModel, table=True):
    __tablename__ = "notifications"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )
    user_id: uuid.UUID = Field(
        foreign_key="users.id",
        nullable=False,
        index=True,
    )
    doc_id: Optional[uuid.UUID] = Field(
        default=None,
        foreign_key="documents.id",
        nullable=True,
    )
    # DB migration 0004 stores notification type as VARCHAR(50), not a native PG enum.
    # Keep NotificationType at the model boundary while binding as string column.
    type: NotificationType = Field(sa_column=Column(String(50), nullable=False))
    title: str = Field(max_length=500, nullable=False)
    body: str = Field(max_length=2000, nullable=False)
    is_read: bool = Field(default=False, nullable=False)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )

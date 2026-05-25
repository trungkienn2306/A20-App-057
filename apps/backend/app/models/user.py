"""
User SQLModel — unified Dev 1 + Dev 2.

Uses UUID PK (Dev 2 standard). Auth fields (hashed_password, status,
student_id) from Dev 1. Department FK from Dev 2.
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel

from app.core.datetime_utils import utc_now
from app.models.enums import UserRole, UserStatus


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )
    email: str = Field(unique=True, index=True, max_length=255, nullable=False)
    hashed_password: str = Field(nullable=False)
    full_name: str = Field(max_length=255, nullable=False)
    role: UserRole = Field(default=UserRole.STUDENT, nullable=False)
    status: UserStatus = Field(default=UserStatus.ACTIVE, nullable=False)

    # Student identifier (nullable for STAFF/APPROVER/ADMIN)
    student_id: Optional[str] = Field(default=None, max_length=50, unique=True, nullable=True)

    # FK to departments
    dept_id: Optional[uuid.UUID] = Field(
        default=None,
        foreign_key="departments.id",
        nullable=True,
    )
    # For STAFF/APPROVER: active working department (may differ from dept_id)
    current_dept_id: Optional[uuid.UUID] = Field(
        default=None,
        foreign_key="departments.id",
        nullable=True,
    )

    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    last_login_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )

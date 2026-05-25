"""
Department SQLModel — owned by Developer 2.

Represents both OFFICE (functional departments) and FACULTY (academic faculties).
All staff users are assigned a dept_id from this table.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel

from app.core.datetime_utils import utc_now
from app.models.enums import DepartmentType


class Department(SQLModel, table=True):
    __tablename__ = "departments"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )
    name: str = Field(max_length=100, unique=True, index=True, nullable=False)
    code: str = Field(max_length=20, unique=True, index=True, nullable=False)
    type: DepartmentType = Field(nullable=False)
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )

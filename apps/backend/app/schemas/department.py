"""
Pydantic schemas for Department CRUD endpoints.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import DepartmentType


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, description="Tên đơn vị")
    code: str = Field(
        min_length=1,
        max_length=20,
        pattern=r"^[A-Z0-9_]+$",
        description="Mã rút gọn (chữ hoa, số, gạch dưới). Ví dụ: PDT, FIT",
    )
    type: DepartmentType = Field(description="OFFICE hoặc FACULTY")


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^[A-Z0-9_]+$")
    type: DepartmentType | None = None


class DepartmentRead(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    type: DepartmentType
    created_at: datetime

    model_config = {"from_attributes": True}

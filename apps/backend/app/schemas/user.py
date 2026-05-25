"""
User management schemas for admin CRUD endpoints.
"""

import math
import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import UserRole, UserStatus


class UserCreate(BaseModel):
    """Create a STAFF or APPROVER account."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    role: UserRole = Field(description="STAFF | APPROVER | ADMIN")
    dept_id: Optional[uuid.UUID] = None
    student_id: Optional[str] = Field(default=None, max_length=50)


class UserRead(BaseModel):
    """Public user representation."""

    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    status: UserStatus
    dept_id: Optional[uuid.UUID]
    dept_name: Optional[str] = None   # Populated by JOIN in API layer
    student_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    """Partial update — all fields optional."""

    full_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    role: Optional[UserRole] = None
    status: Optional[UserStatus] = None
    dept_id: Optional[uuid.UUID] = None
    student_id: Optional[str] = Field(default=None, max_length=50)


class UserListResponse(BaseModel):
    """Paginated user list — mirrors PaginatedResponse<UserRead> on the frontend."""

    items: list[UserRead]
    total: int
    page: int
    size: int
    pages: int = 1  # Computed: ceil(total / size)

    @classmethod
    def build(
        cls,
        items: list[UserRead],
        total: int,
        page: int,
        size: int,
    ) -> "UserListResponse":
        pages = max(1, math.ceil(total / size)) if size > 0 else 1
        return cls(items=items, total=total, page=page, size=size, pages=pages)

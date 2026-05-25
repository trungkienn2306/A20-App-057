"""
RFC 7807 error response schema and shared response models.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

DataT = TypeVar("DataT")


class ErrorResponse(BaseModel):
    """RFC 7807 Problem Details for HTTP APIs."""

    error_code: str = Field(description="Machine-readable error identifier")
    message: str = Field(description="Human-readable error message (Vietnamese)")
    status_code: int = Field(description="HTTP status code")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc).isoformat(),
        description="ISO 8601 timestamp",
    )
    detail: Optional[list] = Field(default=None, description="Field-level validation errors")


class PaginatedResponse(BaseModel, Generic[DataT]):
    """Generic paginated list response."""

    items: List[DataT]
    total: int
    page: int
    size: int
    pages: int

    @classmethod
    def build(cls, items: list, total: int, page: int, size: int) -> "PaginatedResponse":
        pages = (total + size - 1) // size if size > 0 else 0
        return cls(items=items, total=total, page=page, size=size, pages=pages)


class SuccessResponse(BaseModel):
    """Simple success acknowledgement."""

    success: bool = True
    message: str = "Thao tác thành công."

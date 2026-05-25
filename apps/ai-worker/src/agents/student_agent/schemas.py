"""Pydantic schemas for the student agent API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class StudentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    session_id: UUID | None = None


class StudentChatResponse(BaseModel):
    answer: str | None = None
    intent: str = "unknown"
    session_id: str
    requires_form: bool = False
    form_payload: dict[str, Any] | None = None
    timestamp: datetime | None = None


class StudentSessionCreateResponse(BaseModel):
    session_id: str
    created_at: datetime


class StudentChatMessage(BaseModel):
    role: str
    content: str
    intent: str | None = None
    ts: datetime | None = None


class FormActionPayload(BaseModel):
    action: Literal["show_form"]
    doc_type_id: str
    doc_type_name: str
    form_schema: dict[str, Any]


__all__ = [
    "FormActionPayload",
    "StudentChatMessage",
    "StudentChatRequest",
    "StudentChatResponse",
    "StudentSessionCreateResponse",
]

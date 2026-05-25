"""Pydantic schemas for the admin/staff chatbot API."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AdminChatMessage(BaseModel):
    """A single turn in the admin/staff conversation history."""

    role: Literal["user", "assistant"]
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AdminChatRequest(BaseModel):
    """Incoming request to the admin/staff chatbot endpoint."""

    session_id: str | None = None
    message: str = Field(..., min_length=1, max_length=2000)
    user_id: str
    user_role: Literal["admin", "staff"]
    dept_id: str | None = None


class AdminChatResponse(BaseModel):
    """Response returned by the admin/staff chatbot endpoint."""

    session_id: str
    reply: str
    requires_confirmation: bool = False
    confirmation_payload: dict | None = None


class ConfirmationRequest(BaseModel):
    """Payload for confirming a pending write operation."""

    session_id: str
    confirmed: bool
    payload: dict

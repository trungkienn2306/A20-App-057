"""
DocumentType SQLModel — owned by Developer 2.

Stores document categories (Đơn xin nghỉ ốm, Miễn giảm học phí, etc.)
and their N-step workflow configuration as JSONB.

Ground Truth §2.3: Central config table for SLA, workflow, form_schema.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Column, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.core.datetime_utils import utc_now


class DocumentType(SQLModel, table=True):
    __tablename__ = "document_types"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )
    name: str = Field(max_length=100, unique=True, nullable=False)
    description: Optional[str] = Field(default=None, nullable=True)
    sla_hours: int = Field(default=48, nullable=False)

    # ── Submission channel flags (Ground Truth §5) ─────────────────────────────
    is_active: bool = Field(default=True, nullable=False, index=True)
    allow_scan: bool = Field(default=True, nullable=False)
    allow_eform: bool = Field(default=True, nullable=False)

    # ── JSONB: N-step workflow configuration ───────────────────────────────────
    workflow_steps: List[Dict[str, Any]] = Field(
        sa_column=Column(JSONB, nullable=False)
    )

    # ── JSONB: Dynamic form schema for E-Form renderer ─────────────────────────
    form_schema: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column("form_schema", JSONB, nullable=True),
    )

    # ── JSONB: defines which fields AI must extract ────────────────────────────
    required_fields: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        sa_column=Column("required_fields", JSONB, nullable=True),
    )

    # ── AI sample file (Flow 1: admin uploads filled sample form) ─────────────
    sample_markdown: Optional[str] = Field(default=None, nullable=True)
    sample_markdown_url: Optional[str] = Field(default=None, max_length=500, nullable=True)
    sample_status: Optional[str] = Field(default="NONE", max_length=20, nullable=True)

    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )

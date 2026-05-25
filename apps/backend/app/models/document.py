"""
Document SQLModel — owned by Developer 2.

Central entity for the academic document workflow system.
Composite B-Tree index on (current_dept_id, status, sla_deadline) for
O(log n) staff dashboard queries.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Column, DateTime, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.core.datetime_utils import utc_now
from app.models.enums import DocumentStatus, SubmissionType


class Document(SQLModel, table=True):
    __tablename__ = "documents"
    __table_args__ = (
        # Composite B-Tree index for staff dashboard queries
        # Enables O(log n) filter by dept + status + SLA ordering (SRS constraint)
        Index("ix_documents_dept_status_sla", "current_dept_id", "status", "sla_deadline"),
    )

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )

    # ── Ownership (FK to users — table owned by Dev 1) ────────────────────────
    student_id: uuid.UUID = Field(
        foreign_key="users.id",
        nullable=False,
        index=True,
    )

    # ── Classification ────────────────────────────────────────────────────────
    doc_type_id: uuid.UUID = Field(
        foreign_key="document_types.id",
        nullable=False,
        index=True,
    )

    # ── Submission type (Ground Truth §5) ──────────────────────────────────────
    submission_type: SubmissionType = Field(
        default=SubmissionType.SCAN,
        nullable=False,
        index=True,
    )

    # ── Workflow state (FSM) ──────────────────────────────────────────────────
    current_step_index: int = Field(default=0, nullable=False)
    current_dept_id: Optional[uuid.UUID] = Field(
        default=None,
        foreign_key="departments.id",
        nullable=True,
        index=True,
    )
    status: DocumentStatus = Field(
        default=DocumentStatus.SUBMITTED,
        index=True,
        nullable=False,
    )

    # ── Pessimistic lock (claim/unclaim) ──────────────────────────────────────
    # FK to users — table owned by Dev 1
    locked_by_id: Optional[uuid.UUID] = Field(
        default=None,
        foreign_key="users.id",
        nullable=True,
    )
    locked_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )

    # ── SLA tracking ──────────────────────────────────────────────────────────
    sla_deadline: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )

    # ── AI analysis results (written by Dev 3 AI Worker) ─────────────────────
    ai_confidence: Optional[float] = Field(default=None, nullable=True)
    ocr_raw_text: Optional[str] = Field(default=None, nullable=True)
    extracted_data: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )
    # SIS/ERP context data retrieved during AI processing
    external_context: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )

    # ── Storage ───────────────────────────────────────────────────────────────
    # S3/MinIO URL — binary files are NEVER stored in DB
    # Nullable for EFORM submissions (no file upload)
    file_url: Optional[str] = Field(default=None, max_length=2000, nullable=True)

    # ── File metadata (from dev) ───────────────────────────────────────────────
    file_name: Optional[str] = Field(default=None, max_length=500, nullable=True)
    file_size: Optional[int] = Field(default=None, nullable=True)  # bytes
    content_type: Optional[str] = Field(default=None, max_length=100, nullable=True)

    # ── Dynamic form data (EFORM + FULL submissions) ─────────────────────────
    form_data: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column("form_data", JSONB, nullable=True),
    )

    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )
    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )

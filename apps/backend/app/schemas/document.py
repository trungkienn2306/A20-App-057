"""
Pydantic schemas for Document endpoints.

Combines staff schemas (Dev2) and student schemas (Dev1).
All IDs are UUID. DocumentStatus enum from app.models.enums.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.enums import ApprovalAction, DocumentStatus


# ── Locked-by info (shown in UI when document is claimed) ─────────────────────

class LockedByInfo(BaseModel):
    id: uuid.UUID
    display_name: str


# ── Staff: Document list item (staff queue view) ──────────────────────────────

class DocumentListItem(BaseModel):
    id: uuid.UUID
    doc_type_id: uuid.UUID
    doc_type_name: str
    status: DocumentStatus
    current_step_index: int
    sla_deadline: datetime
    is_overdue: bool
    is_near_deadline: bool     # < 4 hours remaining
    locked_by: Optional[LockedByInfo]
    ai_confidence: Optional[float]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Staff: Grouped by doc_type for Swimlane Dashboard (SCR-STF-01) ───────────

class GroupedDocumentList(BaseModel):
    doc_type_id: uuid.UUID
    doc_type_name: str
    documents: List[DocumentListItem]
    total: int


# ── Staff: Document detail (split-screen review SCR-STF-02) ──────────────────

class WorkflowProgressInfo(BaseModel):
    current_step: int
    total_steps: int
    current_dept_name: Optional[str]


class ApprovalHistoryItem(BaseModel):
    actor_name: str
    action: ApprovalAction
    comment: Optional[str]
    step_index: int = Field(default=0, description="Workflow step index at the time of action")
    dept_name: Optional[str] = Field(default=None, description="Department that performed the action")
    previous_status: str = Field(default="", max_length=30)
    new_status: str = Field(default="", max_length=30)
    created_at: datetime


class FormFieldSchema(BaseModel):
    id: str
    type: str
    label: str
    required: bool = False
    allow_multiple: Optional[bool] = None


class FormSchema(BaseModel):
    fields: List[FormFieldSchema] = Field(default_factory=list)


class DocumentDetail(BaseModel):
    id: uuid.UUID
    status: DocumentStatus
    doc_type_id: uuid.UUID
    doc_type_name: str
    file_url: Optional[str] = None  # nullable for EFORM submissions
    form_data: Optional[Dict[str, Any]] = None  # populated for EFORM submissions
    form_schema: Optional[Dict[str, Any] | FormSchema] = None  # preserve metadata while keeping backward compatibility
    workflow_progress: WorkflowProgressInfo
    ai_analysis: Optional[Dict[str, Any]]
    extracted_data: Optional[Dict[str, Any]]
    external_context: Optional[Dict[str, Any]]
    locked_by: Optional[LockedByInfo]
    routing_history: List[ApprovalHistoryItem]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Staff: Workflow action request (FSM transition) ───────────────────────────

class WorkflowActionRequest(BaseModel):
    action: ApprovalAction = Field(description="APPROVE | REJECT | REQUEST_REVISION | VERIFIED")
    comment: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Mandatory for REJECT and REQUEST_REVISION",
    )


# ── Staff: Claim/Unclaim response ─────────────────────────────────────────────

class ClaimResponse(BaseModel):
    id: uuid.UUID
    status: DocumentStatus
    locked_by_id: Optional[uuid.UUID]
    locked_at: Optional[datetime]
    message: str

    model_config = {"from_attributes": True}


# ── Student: Upload response (202 Accepted) ───────────────────────────────────

class DocumentUploadResponse(BaseModel):
    """202 Accepted response after successful document upload."""

    document_id: uuid.UUID
    status: DocumentStatus = DocumentStatus.PENDING_AI
    file_url: Optional[str] = None
    message: str = "Document received and queued for processing"


# ── Student: E-Form submission ────────────────────────────────────────────────

class EFormSubmitResponse(BaseModel):
    """Response after e-form submission."""

    document_id: uuid.UUID
    status: DocumentStatus
    message: str


# ── Student: Workflow progress ────────────────────────────────────────────────

class WorkflowProgress(BaseModel):
    """Current position in the workflow used by the student portal."""

    current_step: int
    total_steps: int
    current_dept_name: str


# ── Student: AI analysis ──────────────────────────────────────────────────────

class AIAnalysis(BaseModel):
    """AI inference summary shown on the document detail page."""

    confidence: Optional[float] = None
    extracted_data: Optional[dict[str, Any]] = None


# ── Student: Routing history item ─────────────────────────────────────────────

class RoutingHistoryItem(BaseModel):
    """One step in the document routing history."""

    dept_name: str
    action: str
    timestamp: datetime


# ── Student: Document list item ───────────────────────────────────────────────

class StudentDocumentListItem(BaseModel):
    """Summary item for the student document list."""

    id: uuid.UUID
    doc_type_id: Optional[uuid.UUID] = None
    document_type_name: str
    file_name: str
    status: DocumentStatus
    current_dept_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Student: Document list response (paginated) ───────────────────────────────

class DocumentListResponse(BaseModel):
    """Paginated document list response."""

    items: list[StudentDocumentListItem]
    total: int
    page: int
    size: int


# ── Student: Document detail ──────────────────────────────────────────────────

class StudentDocumentDetail(StudentDocumentListItem):
    """Full document detail with workflow and AI metadata."""

    file_url: Optional[str] = None  # nullable for EFORM submissions
    form_data: Optional[Dict[str, Any]] = None  # populated for EFORM submissions
    workflow_progress: WorkflowProgress
    ai_analysis: Optional[AIAnalysis] = None
    routing_history: list[RoutingHistoryItem] = []


# ── Student: Upload request ───────────────────────────────────────────────────

class DocumentUploadRequest(BaseModel):
    """Optional metadata sent alongside multipart file upload."""

    doc_type_id: Optional[uuid.UUID] = None

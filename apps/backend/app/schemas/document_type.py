"""
Pydantic schemas for DocumentType and Workflow endpoints.

Ground Truth §2.3: WorkflowStep uses step_index, role, on_reject, dept_name, action_label.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


# ── On-reject config (Ground Truth §4.3) ─────────────────────────────────────

class OnRejectConfig(BaseModel):
    """Configures what happens when a workflow step rejects a document."""
    action: str = Field(
        default="TERMINAL_REJECT",
        description="TERMINAL_REJECT | RETURN_TO_STUDENT | ROUTE_TO_STEP | ROUTE_TO_DEPT",
    )
    reason_required: bool = Field(default=True)
    target_step_index: Optional[int] = Field(default=None)
    target_dept_id: Optional[uuid.UUID] = Field(default=None)


# ── Workflow step schema ──────────────────────────────────────────────────────

class WorkflowStep(BaseModel):
    """A single step in the N-step approval workflow."""

    step_index: int = Field(ge=0, description="0-indexed step order")
    dept_id: uuid.UUID = Field(description="UUID of the processing department")
    dept_name: str = Field(default="", description="Denormalized department name")
    role: str = Field(default="STAFF", description="STAFF or APPROVER")
    action_label: str = Field(default="", description="Display label for timeline UI")
    auto_approve_if_ai_confident: bool = Field(default=False)
    on_reject: OnRejectConfig = Field(
        default_factory=lambda: OnRejectConfig(action="TERMINAL_REJECT", reason_required=True),
    )


class WorkflowUpdateRequest(BaseModel):
    """Request body for PUT .../workflow — updates workflow_steps only."""

    workflow_steps: List[WorkflowStep] = Field(
        min_length=1,
        description="Must contain at least one step. All dept_id values must exist in DB.",
    )

    @model_validator(mode="after")
    def validate_step_order_sequence(self) -> "WorkflowUpdateRequest":
        """Ensure step_index values are sequential starting from 0."""
        orders = [s.step_index for s in self.workflow_steps]
        expected = list(range(len(orders)))
        if sorted(orders) != expected:
            raise ValueError(
                f"step_index phải là dãy liên tiếp bắt đầu từ 0. "
                f"Nhận được: {sorted(orders)}"
            )
        return self


# ── Document Type schemas ─────────────────────────────────────────────────────

class DocumentTypeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, description="Tên loại đơn")
    description: Optional[str] = Field(default=None, description="Mô tả chi tiết")
    sla_hours: int = Field(default=48, ge=1, le=720, description="Giờ tối đa giải quyết")
    is_active: bool = Field(default=True)
    allow_scan: bool = Field(default=True)
    allow_eform: bool = Field(default=True)
    workflow_steps: List[WorkflowStep] = Field(
        default_factory=list, description="Danh sách bước xử lý"
    )
    form_schema: Optional[Dict[str, Any]] = Field(
        default=None, description="Dynamic form schema for E-Form renderer"
    )
    required_fields: Optional[List[Dict[str, Any]]] = Field(
        default=None, description="Định nghĩa trường AI cần trích xuất"
    )


class DocumentTypeUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = None
    sla_hours: Optional[int] = Field(default=None, ge=1, le=720)
    is_active: Optional[bool] = None
    allow_scan: Optional[bool] = None
    allow_eform: Optional[bool] = None
    form_schema: Optional[Dict[str, Any]] = None
    required_fields: Optional[List[Dict[str, Any]]] = None


class DocumentTypeRead(BaseModel):
    id: uuid.UUID
    name: str
    description: Optional[str]
    sla_hours: int
    is_active: bool
    allow_scan: bool
    allow_eform: bool
    workflow_steps: List[Dict[str, Any]]
    form_schema: Optional[Dict[str, Any]]
    required_fields: Optional[List[Dict[str, Any]]]
    sample_markdown: Optional[str] = None
    sample_markdown_url: Optional[str] = None
    sample_status: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class SampleUploadResponse(BaseModel):
    doc_type_id: uuid.UUID
    s3_key: str
    status: str = "PROCESSING"

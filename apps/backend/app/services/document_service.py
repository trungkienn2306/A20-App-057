"""
Document service — staff queue listing with SLA sorting and grouping.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import asc, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.datetime_utils import ensure_utc_aware, utc_now
from app.core.logging_config import get_logger
from app.exceptions.domain import NotFoundException
from app.models.approval import Approval
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.enums import DocumentStatus
from app.schemas.document import (
    ApprovalHistoryItem,
    DocumentDetail,
    DocumentListItem,
    GroupedDocumentList,
    LockedByInfo,
    WorkflowProgressInfo,
)
from app.services.auth_guard import enforce_document_access

logger = get_logger(__name__)

_NEAR_DEADLINE_HOURS = 4


async def list_documents_for_staff(
    dept_id: Optional[uuid.UUID],
    actor_role: str,
    session: AsyncSession,
    status_filter: Optional[DocumentStatus] = None,
    doc_type_id_filter: Optional[uuid.UUID] = None,
    page: int = 1,
    size: int = 50,
) -> List[GroupedDocumentList]:
    """
    Returns documents grouped by doc_type, ordered by sla_deadline ASC.
    STAFF and APPROVER see submitted documents assigned to their active department.
    ADMIN sees all non-terminal documents in the queue.
    """
    stmt = (
        select(Document, DocumentType)
        .join(DocumentType, Document.doc_type_id == DocumentType.id, isouter=True)
        .order_by(asc(Document.sla_deadline))
    )
    filters = _staff_queue_filters(dept_id=dept_id, actor_role=actor_role)
    if filters:
        stmt = stmt.where(*filters)
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    if doc_type_id_filter:
        stmt = stmt.where(Document.doc_type_id == doc_type_id_filter)

    count_stmt = (
        select(Document.doc_type_id, func.count().label("cnt"))
        .join(DocumentType, Document.doc_type_id == DocumentType.id, isouter=True)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
    if status_filter:
        count_stmt = count_stmt.where(Document.status == status_filter)
    if doc_type_id_filter:
        count_stmt = count_stmt.where(Document.doc_type_id == doc_type_id_filter)

    result = await session.execute(stmt.offset((page - 1) * size).limit(size))
    rows = result.all()

    count_result = await session.execute(count_stmt.group_by(Document.doc_type_id))
    group_totals: Dict[uuid.UUID, int] = {row[0]: row[1] for row in count_result.all()}

    # Build doc_type_map from JOIN result (no extra query needed)
    doc_type_map: Dict[uuid.UUID, str] = {}
    documents: List[Document] = []
    for row in rows:
        doc = row[0]
        doc_type = row[1]
        dt_name = doc_type.name if doc_type else "Unknown"
        documents.append(doc)
        doc_type_map[doc.doc_type_id] = dt_name

    # Pre-fetch locked_by users to prevent lazy-load N+1 (Issue #3)
    from app.models.user import User as UserModel
    locked_by_ids = list({d.locked_by_id for d in documents if d.locked_by_id})
    locked_by_map: Dict[uuid.UUID, str] = {}
    if locked_by_ids:
        lb_result = await session.execute(
            select(UserModel.id, UserModel.full_name).where(UserModel.id.in_(locked_by_ids))
        )
        locked_by_map = {row[0]: row[1] for row in lb_result.all()}

    # Group by doc_type
    groups: Dict[uuid.UUID, List[Document]] = {}
    for doc in documents:
        groups.setdefault(doc.doc_type_id, []).append(doc)

    grouped = []
    for dt_id, docs in groups.items():
        grouped.append(
            GroupedDocumentList(
                doc_type_id=dt_id,
                doc_type_name=doc_type_map.get(dt_id, "Unknown"),
                documents=[_to_list_item(d, doc_type_map, locked_by_map) for d in docs],
                total=group_totals.get(dt_id, len(docs)),
            )
        )
    return grouped



async def get_document_detail(
    document_id: uuid.UUID,
    actor_id: uuid.UUID,
    actor_role: str,
    actor_dept_id: Optional[uuid.UUID],
    session: AsyncSession,
) -> DocumentDetail:
    """
    Get full document detail including AI analysis and routing history.
    Uses enforce_document_access() for centralized IDOR prevention (§8.3).
    """
    from app.models.department import Department
    from app.models.user import User

    # Single query: Document + DocumentType + current Department via JOIN
    detail_stmt = (
        select(Document, DocumentType, Department)
        .join(DocumentType, Document.doc_type_id == DocumentType.id, isouter=True)
        .join(Department, Document.current_dept_id == Department.id, isouter=True)
        .where(Document.id == document_id)
    )
    detail_result = await session.execute(detail_stmt)
    detail_row = detail_result.first()
    if not detail_row:
        raise NotFoundException("Đơn")

    doc, doc_type, current_dept = detail_row

    # Centralized access guard (Ground Truth §8.3)
    from app.core.security import UserContext
    user_ctx = UserContext(id=actor_id, role=actor_role, dept_id=actor_dept_id)
    enforce_document_access(
        user=user_ctx,
        document_owner_id=doc.student_id,
        current_step_dept_id=doc.current_dept_id,
    )

    total_steps = len(doc_type.workflow_steps) if doc_type else 0
    current_dept_name = current_dept.name if current_dept else None

    # Load approval history with actor display names
    history_result = await session.execute(
        select(Approval)
        .where(Approval.document_id == document_id)
        .order_by(asc(Approval.created_at))
    )
    approvals = history_result.scalars().all()

    # Batch-load actor names
    actor_ids = list({a.actor_id for a in approvals if a.actor_id})
    actor_name_map: Dict[uuid.UUID, str] = {}
    if actor_ids:
        users_result = await session.execute(
            select(User.id, User.full_name).where(User.id.in_(actor_ids))
        )
        actor_name_map = {row[0]: row[1] for row in users_result.all()}

    # Batch-load dept names for audit history
    dept_ids_in_history = list({a.dept_id for a in approvals if a.dept_id})
    dept_name_map: Dict[uuid.UUID, str] = {}
    if dept_ids_in_history:
        depts_result = await session.execute(
            select(Department.id, Department.name).where(Department.id.in_(dept_ids_in_history))
        )
        dept_name_map = {row[0]: row[1] for row in depts_result.all()}

    history = [
        ApprovalHistoryItem(
            actor_name=actor_name_map.get(a.actor_id, str(a.actor_id)),
            action=a.action,
            comment=a.comment,
            step_index=getattr(a, "step_index", 0),
            dept_name=dept_name_map.get(a.dept_id) if a.dept_id else None,
            previous_status=getattr(a, "previous_status", ""),
            new_status=getattr(a, "new_status", ""),
            created_at=ensure_utc_aware(a.created_at),
        )
        for a in approvals
    ]

    return DocumentDetail(
        id=doc.id,
        status=doc.status,
        doc_type_id=doc.doc_type_id,
        doc_type_name=doc_type.name if doc_type else "",
        file_url=doc.file_url,
        form_data=getattr(doc, "form_data", None),
        form_schema=getattr(doc_type, "form_schema", None) if doc_type else None,
        workflow_progress=WorkflowProgressInfo(
            current_step=doc.current_step_index,
            total_steps=total_steps,
            current_dept_name=current_dept_name,
        ),
        ai_analysis={
            "confidence": doc.ai_confidence,
            "extracted_data": doc.extracted_data,
        } if (doc.ai_confidence is not None or doc.extracted_data is not None) else None,
        extracted_data=doc.extracted_data,
        external_context=doc.external_context,
        locked_by=LockedByInfo(id=doc.locked_by_id, display_name="") if doc.locked_by_id else None,
        routing_history=history,
        created_at=ensure_utc_aware(doc.created_at),
    )


# ── Private helpers ───────────────────────────────────────────────────────────

def _staff_queue_filters(dept_id: Optional[uuid.UUID], actor_role: str) -> List[Any]:
    active_statuses = [
        DocumentStatus.SUBMITTED,
        DocumentStatus.PENDING_AI,
        DocumentStatus.PENDING_REVIEW_MANUAL,
        DocumentStatus.PROCESSING,
        *[getattr(DocumentStatus, f"ROUTED_STEP_{i}") for i in range(10)],
    ]
    filters: List[Any] = [Document.status.in_(active_statuses)]

    if actor_role == "ADMIN":
        return filters

    filters.append(Document.current_dept_id == dept_id)
    return filters


def _to_list_item(
    doc: Document,
    doc_type_map: Dict[uuid.UUID, str],
    locked_by_map: Optional[Dict[uuid.UUID, str]] = None,
) -> DocumentListItem:
    now = utc_now()
    # Normalize sla_deadline to UTC for comparison
    sla = doc.sla_deadline
    if sla.tzinfo is None:
        sla = sla.replace(tzinfo=timezone.utc)

    is_overdue = sla < now
    is_near = sla < (now + timedelta(hours=_NEAR_DEADLINE_HOURS))

    return DocumentListItem(
        id=doc.id,
        doc_type_id=doc.doc_type_id,
        doc_type_name=doc_type_map.get(doc.doc_type_id, "Unknown"),
        status=doc.status,
        current_step_index=doc.current_step_index,
        sla_deadline=ensure_utc_aware(doc.sla_deadline),
        is_overdue=is_overdue,
        # near_deadline is only meaningful when NOT yet overdue
        is_near_deadline=is_near and not is_overdue,
        locked_by=(
            LockedByInfo(
                id=doc.locked_by_id,
                display_name=(locked_by_map or {}).get(doc.locked_by_id, ""),
            )
            if doc.locked_by_id else None
        ),
        ai_confidence=doc.ai_confidence,
        created_at=ensure_utc_aware(doc.created_at),
    )

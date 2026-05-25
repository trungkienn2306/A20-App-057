"""
FSM (Finite State Machine) Approval Engine.

Handles all document state transitions: APPROVE, REJECT, REQUEST_REVISION.
Reads the N-step workflow_steps config from DocumentType to determine routing.

Ground Truth §4.3: REJECT must read on_reject config from workflow_steps[step].
Four on_reject actions supported:
  TERMINAL_REJECT   → doc.status = REJECTED (permanent)
  RETURN_TO_STUDENT → doc.status = NEEDS_UPDATE, current_dept reset
  ROUTE_TO_STEP     → re-route to on_reject.target_step_index
  ROUTE_TO_DEPT     → re-route to step owned by on_reject.target_dept_id

SRS reference: T2.3, DOC-WF-01, DOC-WF-03
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.datetime_utils import utc_now
from app.core.logging_config import get_logger
from app.core.security import UserContext
from app.exceptions.domain import (
    CommentRequiredException,
    ForbiddenException,
    NotFoundException,
    WorkflowValidationException,
)
from app.models.approval import Approval
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.enums import ApprovalAction, DocumentStatus
from app.schemas.document import WorkflowActionRequest
from app.services.auth_guard import enforce_workflow_action
from app.services.notification_service import notify_status_change

logger = get_logger(__name__)

# Holds strong references to background notification tasks so the GC cannot
# collect them before they finish.  The done-callback removes completed tasks.
_background_tasks: set[asyncio.Task] = set()


def _parse_workflow_uuid(value: Any, field_name: str) -> uuid.UUID:
    """Parse UUID from workflow JSONB; raise WorkflowValidationException on bad data.

    Converts a raw JSONB value to uuid.UUID safely. Without this guard, an invalid
    or null dept_id would raise ValueError and propagate as an unhandled HTTP 500.
    """
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError) as exc:
        raise WorkflowValidationException(
            f"Invalid UUID for '{field_name}' in workflow config: {value!r}"
        ) from exc


async def _safe_notify(
    *,
    document_id: uuid.UUID,
    student_id: uuid.UUID,
    new_status: str,
    comment: Optional[str],
) -> None:
    """Fire-and-forget wrapper for notify_status_change. Must never raise."""
    try:
        await notify_status_change(
            document_id=document_id,
            student_id=student_id,
            new_status=new_status,
            comment=comment,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Notification dispatch failed for doc %s: %s", document_id, exc)


# States that allow workflow actions (cannot act on terminal states)
_ACTIONABLE_STATUSES = {
    DocumentStatus.PENDING_REVIEW_MANUAL,
    DocumentStatus.PROCESSING,
    DocumentStatus.NEEDS_UPDATE,
    *[getattr(DocumentStatus, f"ROUTED_STEP_{i}") for i in range(10)],
}

# Actions that REQUIRE a comment (reject / request revision)
_COMMENT_REQUIRED_ACTIONS = {ApprovalAction.REJECTED, ApprovalAction.REQUEST_REVISION}


async def process_workflow_action(
    document_id: uuid.UUID,
    actor_id: uuid.UUID,
    actor_role: str,
    actor_dept_id: Optional[uuid.UUID],
    payload: WorkflowActionRequest,
    session: AsyncSession,
) -> Document:
    """
    Advance or terminate the document's FSM state.

    Rules:
    - Staff can only act on documents in their department
    - Comment is MANDATORY for REJECT (unless on_reject.reason_required=False)
      and always mandatory for REQUEST_REVISION
    - APPROVE: advances to next step or sets APPROVED_FINAL if at last step
    - REJECT: routing per on_reject config (§4.3)
    - REQUEST_REVISION: sends back to student (NEEDS_UPDATE), comment mandatory
    - Every action writes an Approval audit row with step_index, dept_id,
      previous_status, new_status
    """
    doc = await session.get(Document, document_id)
    if not doc:
        raise NotFoundException("Đơn")

    previous_status = doc.status.value

    # Load workflow configuration first — needed for enforce_workflow_action role check
    doc_type = await session.get(DocumentType, doc.doc_type_id)
    if not doc_type:
        raise NotFoundException("Loại đơn")

    workflow_steps: List[Dict[str, Any]] = doc_type.workflow_steps or []
    current_step_index = doc.current_step_index or 0

    # Centralized FSM guard — checks: actionable state (422), role-step
    # match / anti-pattern #5 (403), claim ownership (409). §8.3 + §8.7
    enforce_workflow_action(
        user=UserContext(id=actor_id, role=actor_role, dept_id=actor_dept_id),
        doc_status=doc.status.value,
        action=payload.action.value,
        doc_locked_by_id=doc.locked_by_id,
        workflow_steps=workflow_steps,
        current_step_index=current_step_index,
    )

    # STAFF/APPROVER department isolation (belt-and-suspenders after access guard)
    if actor_dept_id and doc.current_dept_id and doc.current_dept_id != actor_dept_id:
        raise ForbiddenException("Đơn này không thuộc phòng ban của bạn.")

    # Get current step config for on_reject resolution
    current_step_config: Dict[str, Any] = {}
    if 0 <= current_step_index < len(workflow_steps):
        current_step_config = workflow_steps[current_step_index]

    # Resolve on_reject config (Ground Truth §4.3)
    on_reject_raw = current_step_config.get("on_reject", {})
    on_reject_action = on_reject_raw.get("action", "TERMINAL_REJECT")
    on_reject_reason_required = on_reject_raw.get("reason_required", True)
    on_reject_target_step = on_reject_raw.get("target_step_index")
    on_reject_target_dept_raw = on_reject_raw.get("target_dept_id")
    on_reject_target_dept = (
        _parse_workflow_uuid(on_reject_target_dept_raw, "on_reject.target_dept_id")
        if on_reject_target_dept_raw
        else None
    )

    # Comment validation:
    # - REQUEST_REVISION always requires a comment
    # - REJECTED requires comment when on_reject.reason_required=True (default)
    if payload.action == ApprovalAction.REQUEST_REVISION:
        if not payload.comment or not payload.comment.strip():
            raise CommentRequiredException()
    elif payload.action == ApprovalAction.REJECTED and on_reject_reason_required:
        if not payload.comment or not payload.comment.strip():
            raise CommentRequiredException()

    # ── Apply state transition ────────────────────────────────────────────────

    if payload.action == ApprovalAction.REJECTED:
        if previous_status == DocumentStatus.PENDING_AI.value:
            doc.status = DocumentStatus.REJECTED
            doc.locked_by_id = None
            doc.locked_at = None
            logger.info("Document %s PENDING_AI rejected by actor %s", document_id, actor_id)
        else:
            _apply_reject_routing(
                doc=doc,
                on_reject_action=on_reject_action,
                on_reject_target_step=on_reject_target_step,
                on_reject_target_dept=on_reject_target_dept,
                workflow_steps=workflow_steps,
                document_id=document_id,
                actor_id=actor_id,
            )

    elif payload.action == ApprovalAction.REQUEST_REVISION:
        doc.status = DocumentStatus.NEEDS_UPDATE
        doc.locked_by_id = None
        doc.locked_at = None
        logger.info("Document %s REQUEST_REVISION by actor %s", document_id, actor_id)

    elif payload.action in (ApprovalAction.APPROVED, ApprovalAction.VERIFIED):
        next_index = current_step_index + 1

        if next_index < len(workflow_steps):
            # Advance to next step in workflow
            next_step = workflow_steps[next_index]
            next_dept_id = _parse_workflow_uuid(next_step["dept_id"], "dept_id")

            doc.current_step_index = next_index
            doc.current_dept_id = next_dept_id
            doc.locked_by_id = None
            doc.locked_at = None
            doc.status = _step_status(next_index)

            logger.info(
                "Document %s advanced to step %s (dept=%s)",
                document_id,
                next_index,
                next_dept_id,
            )
        else:
            # All steps complete — final approval
            doc.status = DocumentStatus.APPROVED_FINAL
            doc.locked_by_id = None
            doc.locked_at = None
            logger.info("Document %s APPROVED_FINAL by actor %s", document_id, actor_id)

    elif payload.action == ApprovalAction.TRANSFERRED:
        # Manual override transfer (admin use case)
        doc.locked_by_id = None
        doc.locked_at = None
        logger.info("Document %s TRANSFERRED by actor %s", document_id, actor_id)

    # ── Update timestamp ──────────────────────────────────────────────────────
    doc.updated_at = utc_now()

    new_status = doc.status.value

    # ── Write audit trail row (§5.2 — full audit fields) ─────────────────────
    approval = Approval(
        document_id=document_id,
        actor_id=actor_id,
        action=payload.action,
        comment=payload.comment,
        step_index=current_step_index,
        dept_id=actor_dept_id,
        previous_status=previous_status,
        new_status=new_status,
    )
    session.add(approval)
    session.add(doc)
    await session.commit()
    await session.refresh(doc)

    # ARCHITECTURAL NOTE: Notification is intentionally sent AFTER commit.
    # The document state is the source of truth — if notification fails, the
    # workflow transition is NOT rolled back (fire-and-forget by design).
    # A strong reference is kept in _background_tasks so the GC cannot silently
    # collect the coroutine before it finishes. The done-callback removes it
    # once complete and logs any unexpected exceptions.
    # For guaranteed delivery, replace with an outbox / task queue in the future.
    task = asyncio.create_task(
        _safe_notify(
            document_id=document_id,
            student_id=doc.student_id,
            new_status=new_status,
            comment=payload.comment,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return doc


def _apply_reject_routing(
    *,
    doc: Document,
    on_reject_action: str,
    on_reject_target_step: Optional[int],
    on_reject_target_dept: Optional[uuid.UUID],
    workflow_steps: List[Dict[str, Any]],
    document_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> None:
    """
    Apply the on_reject routing per Ground Truth §4.3.

    Actions:
      TERMINAL_REJECT   → Permanently rejected, no further action possible
      RETURN_TO_STUDENT → Back to student for correction (NEEDS_UPDATE)
      ROUTE_TO_STEP     → Re-route to a specific step index
      ROUTE_TO_DEPT     → Re-route to the first step owned by target_dept_id
    """
    doc.locked_by_id = None
    doc.locked_at = None

    if on_reject_action == "TERMINAL_REJECT":
        doc.status = DocumentStatus.REJECTED
        logger.info(
            "Document %s TERMINAL_REJECT by actor %s", document_id, actor_id
        )

    elif on_reject_action == "RETURN_TO_STUDENT":
        doc.status = DocumentStatus.NEEDS_UPDATE
        logger.info(
            "Document %s RETURN_TO_STUDENT on reject by actor %s",
            document_id,
            actor_id,
        )

    elif on_reject_action == "ROUTE_TO_STEP":
        if on_reject_target_step is None:
            raise WorkflowValidationException(
                "ROUTE_TO_STEP requires target_step_index but none configured."
            )
        if not (0 <= on_reject_target_step < len(workflow_steps)):
            raise WorkflowValidationException(
                f"target_step_index {on_reject_target_step} is out of range "
                f"(workflow has {len(workflow_steps)} steps)."
            )
        target_step = workflow_steps[on_reject_target_step]
        target_dept_id = _parse_workflow_uuid(target_step["dept_id"], "dept_id")
        doc.current_step_index = on_reject_target_step
        doc.current_dept_id = target_dept_id
        doc.status = _step_status(on_reject_target_step)
        logger.info(
            "Document %s ROUTE_TO_STEP %s (dept=%s) on reject",
            document_id,
            on_reject_target_step,
            target_dept_id,
        )

    elif on_reject_action == "ROUTE_TO_DEPT":
        if on_reject_target_dept is None:
            raise WorkflowValidationException(
                "ROUTE_TO_DEPT requires target_dept_id but none configured."
            )
        # Find first step owned by target department
        target_step_index = _find_step_by_dept(workflow_steps, on_reject_target_dept)
        if target_step_index is None:
            raise WorkflowValidationException(
                f"No workflow step found for dept {on_reject_target_dept}."
            )
        doc.current_step_index = target_step_index
        doc.current_dept_id = on_reject_target_dept
        doc.status = _step_status(target_step_index)
        logger.info(
            "Document %s ROUTE_TO_DEPT %s (step=%s) on reject",
            document_id,
            on_reject_target_dept,
            target_step_index,
        )

    else:
        # Unknown action — fail safe: terminal reject
        logger.warning(
            "Unknown on_reject action '%s' for document %s — defaulting to TERMINAL_REJECT",
            on_reject_action,
            document_id,
        )
        doc.status = DocumentStatus.REJECTED


def _find_step_by_dept(
    workflow_steps: List[Dict[str, Any]],
    dept_id: uuid.UUID,
) -> Optional[int]:
    """Return the index of the first step belonging to dept_id, or None."""
    for idx, step in enumerate(workflow_steps):
        step_dept = step.get("dept_id")
        if step_dept and _parse_workflow_uuid(step_dept, "dept_id") == dept_id:
            return idx
    return None


def _step_status(step_index: int) -> DocumentStatus:
    """Map step index to a ROUTED_STEP_X status string."""
    attr = f"ROUTED_STEP_{step_index}"
    status = getattr(DocumentStatus, attr, None)
    if status is None:
        # Fallback for steps beyond the enum range (shouldn't happen in practice)
        return DocumentStatus.PROCESSING
    return status

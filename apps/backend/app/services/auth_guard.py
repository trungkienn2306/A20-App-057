"""
Centralized document access guard — Ground Truth §8.3.

enforce_document_access() is the single authoritative function for
IDOR prevention across all document endpoints. All access-control
logic must go through here, never inline in endpoint handlers.

enforce_workflow_action() must be called before any FSM action to
validate role-step matching (anti-pattern #5) and claim ownership.

Access rules:
  STUDENT  → may only access their own documents (owner_id == user.id)
  STAFF    → must belong to the current-step department (dept_id match)
  APPROVER → same dept check as STAFF
  ADMIN    → unrestricted access
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException, status

from app.core.security import UserContext

# FSM: states that allow workflow actions
_ACTIONABLE_STATUSES: Set[str] = {
    "PENDING_REVIEW_MANUAL",
    "PROCESSING",
    "NEEDS_UPDATE",
    *[f"ROUTED_STEP_{i}" for i in range(10)],
}


class ValidationException(HTTPException):
    """
    Business-rule validation error (422 Unprocessable Entity).

    Raised when input passes structural validation but violates a
    domain-level constraint, e.g. submitting an E-Form for a doc_type
    that has `allow_eform=False`, or resubmitting a non-rejected doc.
    """

    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error_code": error_code,
                "message": message,
                "status_code": 422,
            },
        )


def enforce_document_access(
    *,
    user: UserContext,
    document_owner_id: uuid.UUID,
    current_step_dept_id: Optional[uuid.UUID],
    context: str = "document",
) -> None:
    """
    Enforce role-based access to a document. Raises HTTP 403 on violation.

    Args:
        user:                 Authenticated user context from JWT.
        document_owner_id:    UUID of the student who submitted the document.
        current_step_dept_id: Department responsible for the current workflow step.
                              May be None for terminal/completed documents.
        context:              Human-readable label used in error messages.

    Raises:
        HTTPException 403 if the user is not permitted to access the document.
    """

    # ADMIN bypass — unrestricted
    if user.role == "ADMIN":
        return

    # STUDENT — ownership check only
    if user.role == "STUDENT":
        if user.id != document_owner_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error_code": "AUTH_FORBIDDEN_OWNERSHIP",
                    "message": "Bạn không có quyền truy cập vào hồ sơ này.",
                    "status_code": 403,
                },
            )
        return

    # STAFF / APPROVER — must belong to current-step department
    if user.role in ("STAFF", "APPROVER"):
        if current_step_dept_id is None:
            # Document is in a terminal state; staff can still view
            return
        if user.dept_id != current_step_dept_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error_code": "AUTH_FORBIDDEN_DEPT",
                    "message": (
                        "Hồ sơ này không thuộc phòng ban của bạn "
                        "ở bước xử lý hiện tại."
                    ),
                    "status_code": 403,
                },
            )
        return

    # Unknown role — deny by default (fail-safe)
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "error_code": "AUTH_FORBIDDEN_ROLE",
            "message": "Bạn không có quyền truy cập vào khu vực hoặc chức năng này.",
            "status_code": 403,
        },
    )


def enforce_workflow_action(
    *,
    user: UserContext,
    doc_status: str,
    action: str,
    doc_locked_by_id: Optional[uuid.UUID],
    workflow_steps: List[Dict[str, Any]],
    current_step_index: int,
) -> None:
    """
    Validate that the user is allowed to perform an FSM action on this document.
    Must be called AFTER enforce_document_access(). Raises HTTP 403 or 409/422.

    Checks (in order per §8.7 error priority):
      1. Document must be in an actionable status (422)
      2. Actor role must match the step's required role (403) — anti-pattern #5
      3. Document must not be claimed by another user (409)

    Args:
        user:               Authenticated user context from JWT.
        doc_status:         Current document status string.
        action:             Requested workflow action string.
        doc_locked_by_id:   UUID of the staff who currently holds the claim.
        workflow_steps:     The doc_type's workflow_steps JSONB list.
        current_step_index: Zero-based index of the current workflow step.

    Raises:
        HTTPException 422 if document is not in an actionable state.
        HTTPException 403 if actor role does not match step role requirement.
        HTTPException 409 if document is claimed by another user.
    """

    # 1. Actionable state check
    is_pending_ai_reject = doc_status == "PENDING_AI" and action == "REJECTED"
    if doc_status == "PENDING_AI":
        if not is_pending_ai_reject:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error_code": "INVALID_DOCUMENT_STATE",
                    "message": (
                        f"Không thể thao tác trên hồ sơ ở trạng thái '{doc_status}'. "
                        "Hồ sơ phải đang chờ xử lý hoặc đang trong luồng."
                    ),
                    "status_code": 422,
                },
            )
        if user.role not in ("STAFF", "APPROVER", "ADMIN"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error_code": "AUTH_FORBIDDEN_ROLE",
                    "message": "Bạn không có quyền truy cập vào khu vực hoặc chức năng này.",
                    "status_code": 403,
                },
            )
    elif doc_status not in _ACTIONABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error_code": "INVALID_DOCUMENT_STATE",
                "message": (
                    f"Không thể thao tác trên hồ sơ ở trạng thái '{doc_status}'. "
                    "Hồ sơ phải đang chờ xử lý hoặc đang trong luồng."
                ),
                "status_code": 422,
            },
        )

    # 2. Role-step matching (Anti-pattern #5)
    if (
        not is_pending_ai_reject
        and workflow_steps
        and 0 <= current_step_index < len(workflow_steps)
    ):
        step = workflow_steps[current_step_index]
        required_role: Optional[str] = step.get("role")
        if required_role and user.role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error_code": "AUTH_FORBIDDEN_STEP_ROLE",
                    "message": (
                        f"Bước xử lý này yêu cầu vai trò '{required_role}'. "
                        f"Tài khoản của bạn là '{user.role}'."
                    ),
                    "status_code": 403,
                },
            )

    # 3. Claim ownership check — only the lock holder can act
    if doc_locked_by_id is not None and doc_locked_by_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "RESOURCE_ALREADY_CLAIMED",
                "message": "Hồ sơ đang được chuyên viên khác thụ lý. Vui lòng chọn hồ sơ khác.",
                "status_code": 409,
            },
        )

"""
Notification service — creates DB-backed notifications for students and handlers.

Called by FSM after terminal status transitions and by submit endpoints when a
new document enters the workflow. Inserts rows into the `notifications` table
so GET /api/v1/notifications can serve real data instead of mocks.

Trigger conditions:
  SUBMITTED              → student confirmation
  APPROVED_FINAL         → student approval notification
  REJECTED               → student rejection notification
  INVALID_IMAGE_REJECTED → student rejection notification
  NEEDS_UPDATE           → student revision request notification
  NEW_SUBMISSION         → admin/staff/approver queue notification

Hook point: call notify_status_change() AFTER the DB commit in
process_workflow_action() so notification failure does NOT roll back the FSM
transition. For SUBMITTED/new submission fan-out: call the helpers BEFORE
commit in the submit endpoints.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Optional

from sqlalchemy import and_, insert, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.datetime_utils import utc_now
from app.core.logging_config import get_logger
from app.models.notification import Notification
from app.models.user import User
from app.models.enums import UserRole, UserStatus
from app.schemas.notification import NotificationType

logger = get_logger(__name__)

# Statuses that trigger a student notification
_NOTIFY_STATUSES = {
    "SUBMITTED",
    "APPROVED_FINAL",
    "REJECTED",
    "INVALID_IMAGE_REJECTED",
    "NEEDS_UPDATE",
}

# Status → (NotificationType, Vietnamese title)
_STATUS_MAP: dict[str, tuple[NotificationType, str]] = {
    "SUBMITTED": (NotificationType.DOCUMENT_STATUS, "Hồ sơ đã nộp thành công"),
    "APPROVED_FINAL": (NotificationType.DOCUMENT_APPROVED, "Hồ sơ đã được duyệt"),
    "REJECTED": (NotificationType.DOCUMENT_REJECTED, "Hồ sơ bị từ chối"),
    "INVALID_IMAGE_REJECTED": (
        NotificationType.DOCUMENT_REJECTED,
        "Hồ sơ bị từ chối do ảnh không hợp lệ",
    ),
    "NEEDS_UPDATE": (NotificationType.NEEDS_UPDATE, "Hồ sơ cần bổ sung"),
}


def _resolve(status: str) -> tuple[NotificationType, str]:
    """Map a DocumentStatus string to (NotificationType, Vietnamese title)."""
    if status in _STATUS_MAP:
        return _STATUS_MAP[status]
    if status.startswith("ROUTED_STEP_"):
        return (NotificationType.DOCUMENT_STATUS, "Hồ sơ đã được chuyển tiếp")
    return (NotificationType.DOCUMENT_STATUS, f"Cập nhật trạng thái hồ sơ")


async def create_notification(
    *,
    session: AsyncSession,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    status: str,
    comment: Optional[str] = None,
) -> Notification:
    """
    Insert a notification row into the DB.

    Caller is responsible for committing the session.
    The `body` is set to the staff comment when provided, otherwise falls back
    to the title so the student always sees a meaningful message.
    """
    ntype, title = _resolve(status)
    body = comment.strip() if comment and comment.strip() else title

    notif = Notification(
        user_id=user_id,
        doc_id=document_id,
        type=ntype,
        title=title,
        body=body,
    )
    session.add(notif)
    logger.info(
        "[NOTIFY] inserted document=%s user=%s status=%s",
        document_id,
        user_id,
        status,
    )
    return notif


async def create_submission_queue_notifications(
    *,
    session: AsyncSession,
    document_id: uuid.UUID,
    target_dept_id: Optional[uuid.UUID],
    doc_type_name: str,
) -> int:
    """
    Fan out a "new submission" notification to relevant handlers.

    Recipients:
    - every ACTIVE admin (global visibility)
    - ACTIVE staff/approvers assigned to the first workflow department via
      either `dept_id` or `current_dept_id`
    """
    recipient_clause = User.role == UserRole.ADMIN
    if target_dept_id is not None:
        recipient_clause = or_(
            recipient_clause,
            and_(
                User.role.in_([UserRole.STAFF, UserRole.APPROVER]),
                or_(
                    User.dept_id == target_dept_id,
                    User.current_dept_id == target_dept_id,
                ),
            ),
        )

    stmt = select(User).where(
        User.status == UserStatus.ACTIVE,
        recipient_clause,
    )
    result = await session.execute(stmt)
    recipients = result.scalars().all()
    if not recipients:
        return 0

    title = "Có đơn mới cần xử lý"
    body = f"Đơn '{doc_type_name}' vừa được sinh viên nộp và đang chờ xử lý."
    created_at = utc_now()
    notification_rows = [
        {
            "id": uuid.uuid4(),
            "user_id": recipient.id,
            "doc_id": document_id,
            "type": NotificationType.SYSTEM,
            "title": title,
            "body": body,
            "is_read": False,
            "created_at": created_at,
        }
        for recipient in recipients
    ]
    await session.execute(insert(Notification), notification_rows)

    logger.info(
        "[NOTIFY] queued submission notifications document=%s recipients=%s dept=%s",
        document_id,
        len(recipients),
        target_dept_id,
    )
    return len(recipients)


async def notify_status_change(
    *,
    document_id: uuid.UUID,
    student_id: uuid.UUID,
    new_status: str,
    comment: Optional[str] = None,
    session: Optional[AsyncSession] = None,
) -> None:
    """
    Fire-and-forget notification after an FSM state transition.

    When `session` is provided, inserts a DB row immediately (caller must commit).
    When `session` is None (legacy / fire-and-forget from asyncio.ensure_future),
    opens its own session and commits in one shot.

    Only notifies for statuses in _NOTIFY_STATUSES to avoid spam on
    intermediate routing states.
    """
    if new_status not in _NOTIFY_STATUSES:
        return

    if session is not None:
        await create_notification(
            session=session,
            user_id=student_id,
            document_id=document_id,
            status=new_status,
            comment=comment,
        )
        return

    # No session provided — open a new one (used by asyncio.create_task callers)
    from app.core.db import AsyncSessionLocal  # local import to avoid circular deps

    try:
        async with asyncio.timeout(10):
            async with AsyncSessionLocal() as _session:
                await create_notification(
                    session=_session,
                    user_id=student_id,
                    document_id=document_id,
                    status=new_status,
                    comment=comment,
                )
                await _session.commit()
    except TimeoutError:
        logger.error(
            "[NOTIFY] Timed out inserting notification for document=%s student=%s status=%s",
            document_id,
            student_id,
            new_status,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "[NOTIFY] Failed to insert notification for document=%s student=%s status=%s: %s",
            document_id,
            student_id,
            new_status,
            exc,
        )

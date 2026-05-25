"""
Notifications API — DB-backed student notifications.

Phase 3: replaces mock data with real queries against the `notifications` table.

Routes:
  GET  /api/v1/notifications          — list current user's notifications (newest first)
  PATCH /api/v1/notifications/read-all — mark all unread notifications as read
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.api.dependencies.auth import get_current_user
from app.core.datetime_utils import ensure_utc_aware
from app.core.db import get_session
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationItem

router = APIRouter()

_LIST_LIMIT = 50  # Max notifications returned per request


@router.get("", response_model=list[NotificationItem])
async def list_notifications(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[NotificationItem]:
    """Return up to 50 notifications for the authenticated user, newest first."""
    stmt = (
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(_LIST_LIMIT)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()
    return [
        NotificationItem(
            id=row.id,
            type=row.type,
            title=row.title,
            body=row.body,
            is_read=row.is_read,
            created_at=ensure_utc_aware(row.created_at),
            doc_id=row.doc_id,
        )
        for row in rows
    ]


@router.patch("/read-all", response_model=dict[str, Any])
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Mark all unread notifications as read for the current user."""
    stmt = (
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.is_read == False,  # noqa: E712
        )
        .values(is_read=True)
        .execution_options(synchronize_session="fetch")
    )
    result = await session.execute(stmt)
    await session.commit()
    return {"success": True, "updated_count": result.rowcount}

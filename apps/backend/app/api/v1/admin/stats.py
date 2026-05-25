"""
Admin Stats API.

Endpoints:
  GET  /api/v1/admin/stats  — System-wide counters for dashboard
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select, func

from app.core.db import get_session
from app.core.security import UserContext, require_admin
from app.models.department import Department
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.enums import DocumentStatus, UserRole, UserStatus
from app.models.user import User
from app.schemas.stats import AdminStatsResponse

router = APIRouter(prefix="/admin/stats")


@router.get(
    "",
    response_model=AdminStatsResponse,
    summary="Dashboard statistics",
)
async def get_admin_stats(
    _current_user: UserContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AdminStatsResponse:
    """
    Return aggregate counts for the admin dashboard:
    - total users by role
    - total departments / document types
    - documents grouped by status
    """
    # Users
    total_users = (await session.execute(select(func.count()).select_from(User))).scalar_one()
    active_users = (
        await session.execute(
            select(func.count()).select_from(User).where(User.status == UserStatus.ACTIVE)
        )
    ).scalar_one()

    # By role
    role_rows = (
        await session.execute(
            select(User.role, func.count()).group_by(User.role)
        )
    ).all()
    users_by_role = {row[0]: row[1] for row in role_rows}

    # Departments & document types
    total_departments = (
        await session.execute(select(func.count()).select_from(Department))
    ).scalar_one()
    total_document_types = (
        await session.execute(select(func.count()).select_from(DocumentType))
    ).scalar_one()

    # Documents
    total_documents = (
        await session.execute(select(func.count()).select_from(Document))
    ).scalar_one()

    status_rows = (
        await session.execute(
            select(Document.status, func.count()).group_by(Document.status)
        )
    ).all()
    documents_by_status = {row[0]: row[1] for row in status_rows}

    pending_count = sum(
        documents_by_status.get(s, 0)
        for s in DocumentStatus
        if s not in (DocumentStatus.APPROVED_FINAL, DocumentStatus.REJECTED, DocumentStatus.INVALID_IMAGE_REJECTED)
    )

    return AdminStatsResponse(
        total_users=total_users,
        active_users=active_users,
        users_by_role=users_by_role,
        total_departments=total_departments,
        total_document_types=total_document_types,
        total_documents=total_documents,
        documents_by_status=documents_by_status,
        pending_documents=pending_count,
        approved_documents=documents_by_status.get(DocumentStatus.APPROVED_FINAL, 0),
        rejected_documents=documents_by_status.get(DocumentStatus.REJECTED, 0)
        + documents_by_status.get(DocumentStatus.INVALID_IMAGE_REJECTED, 0),
    )

"""
Admin User Management API.

Endpoints:
  GET  /api/v1/admin/users        — List all users (paginated, role/status filter)
  POST /api/v1/admin/users        — Create STAFF/APPROVER/ADMIN account
  GET  /api/v1/admin/users/{id}   — Get user detail
  PUT  /api/v1/admin/users/{id}   — Update user (role, dept_id, status)
"""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.datetime_utils import ensure_utc_aware
from app.core.db import get_session
from app.core.security import UserContext, require_admin
from app.models.department import Department
from app.models.enums import UserRole, UserStatus
from app.schemas.user import UserCreate, UserListResponse, UserRead, UserUpdate
from app.services.user_service import (
    UserAlreadyExistsError,
    UserNotFoundError,
    create_staff_user,
    get_user_by_id,
    list_users_with_dept,
    update_user,
)

router = APIRouter(prefix="/admin/users")


async def _to_user_read(user, session: AsyncSession) -> UserRead:
    dept_name = None
    if user.dept_id:
        dept = await session.get(Department, user.dept_id)
        dept_name = dept.name if dept else None
    return UserRead.model_validate(
        {
            **user.model_dump(),
            "dept_name": dept_name,
            "created_at": ensure_utc_aware(user.created_at),
            "updated_at": ensure_utc_aware(user.updated_at),
        }
    )


@router.get(
    "",
    response_model=UserListResponse,
    summary="List all users",
)
async def list_all_users(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    role: Optional[UserRole] = Query(default=None),
    status_filter: Optional[UserStatus] = Query(default=None, alias="status"),
    _current_user: UserContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserListResponse:
    """Return paginated list of all users with optional filters."""
    user_rows, total = await list_users_with_dept(
        session=session,
        page=page,
        size=size,
        role_filter=role,
        status_filter=status_filter,
    )
    items = [
        UserRead(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=u.role,
            status=u.status,
            dept_id=u.dept_id,
            dept_name=dept_name,
            student_id=u.student_id,
            created_at=ensure_utc_aware(u.created_at),
            updated_at=ensure_utc_aware(u.updated_at),
        )
        for u, dept_name in user_rows
    ]
    return UserListResponse.build(items=items, total=total, page=page, size=size)


@router.post(
    "",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create STAFF/APPROVER/ADMIN account",
)
async def create_user(
    body: UserCreate,
    _current_user: UserContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    """Admin creates a staff, approver, or admin account."""
    try:
        user = await create_staff_user(payload=body, session=session)
        await session.commit()
    except UserAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "USER_ALREADY_EXISTS",
                "message": "Email hoặc mã định danh đã tồn tại trong hệ thống.",
                "status_code": 409,
            },
        )
    return await _to_user_read(user, session)


@router.get(
    "/{user_id}",
    response_model=UserRead,
    summary="Get user detail",
)
async def get_user(
    user_id: uuid.UUID,
    _current_user: UserContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    """Get full user detail by ID."""
    try:
        user = await get_user_by_id(user_id=user_id, session=session)
    except UserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": "USER_NOT_FOUND",
                "message": "Không tìm thấy người dùng.",
                "status_code": 404,
            },
        )
    return await _to_user_read(user, session)


@router.put(
    "/{user_id}",
    response_model=UserRead,
    summary="Update user (role, dept, status)",
)
async def update_user_endpoint(
    user_id: uuid.UUID,
    body: UserUpdate,
    _current_user: UserContext = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    """Partial update of user role, department, or account status."""
    try:
        user = await update_user(user_id=user_id, payload=body, session=session)
        await session.commit()
    except UserAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "USER_ALREADY_EXISTS",
                "message": "Email hoặc mã định danh đã tồn tại trong hệ thống.",
                "status_code": 409,
            },
        )
    except UserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": "USER_NOT_FOUND",
                "message": "Không tìm thấy người dùng.",
                "status_code": 404,
            },
        )
    return await _to_user_read(user, session)

"""
User management service — admin operations for STAFF/APPROVER accounts.
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.datetime_utils import utc_now
from app.core.security import hash_password
from app.models.department import Department
from app.models.enums import UserRole, UserStatus
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate

# Roles that must have a dept_id assigned
_ROLES_REQUIRING_DEPT = {UserRole.STAFF, UserRole.APPROVER}


class UserAlreadyExistsError(Exception):
    """Raised when email already exists."""


class UserNotFoundError(Exception):
    """Raised when user is not found."""


async def _validate_dept_id(
    dept_id: Optional[uuid.UUID],
    role: UserRole,
    session: AsyncSession,
) -> None:
    """
    Validate that dept_id is provided and exists for roles that require it.

    Raises HTTP 422 when:
      - Role is STAFF/APPROVER and dept_id is None
      - dept_id is provided but does not exist in departments table
    """
    if role in _ROLES_REQUIRING_DEPT:
        if dept_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error_code": "VALIDATION_DEPT_REQUIRED",
                    "message": "Nhân viên và người phê duyệt phải thuộc một phòng ban.",
                    "status_code": 422,
                },
            )

    if dept_id is not None:
        dept = await session.get(Department, dept_id)
        if dept is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error_code": "VALIDATION_DEPT_NOT_FOUND",
                    "message": f"Phòng ban {dept_id} không tồn tại.",
                    "status_code": 422,
                },
            )


async def create_staff_user(payload: UserCreate, session: AsyncSession) -> User:
    """
    Create a STAFF, APPROVER, or ADMIN account.

    Raises:
        HTTPException 422: dept_id missing for STAFF/APPROVER, or dept not found.
        UserAlreadyExistsError: email already registered.
    """
    normalized_dept_id = payload.dept_id
    if payload.role in {UserRole.STUDENT, UserRole.ADMIN}:
        normalized_dept_id = None

    await _validate_dept_id(normalized_dept_id, payload.role, session)

    new_user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        status=UserStatus.ACTIVE,
        dept_id=normalized_dept_id,
        current_dept_id=normalized_dept_id,
        student_id=payload.student_id if payload.role == UserRole.STUDENT else None,
    )
    session.add(new_user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise UserAlreadyExistsError("Email is already registered") from exc
    await session.refresh(new_user)
    return new_user


async def list_users_with_dept(
    session: AsyncSession,
    page: int = 1,
    size: int = 20,
    role_filter: Optional[UserRole] = None,
    status_filter: Optional[UserStatus] = None,
) -> tuple[list[tuple["User", Optional[str]]], int]:
    """
    Return paginated user list with optional dept_name JOIN.

    Returns list of (User, dept_name | None) tuples.
    """
    stmt = select(User, Department.name.label("dept_name")).outerjoin(
        Department, User.dept_id == Department.id
    )
    count_stmt = select(func.count()).select_from(User)

    if role_filter:
        stmt = stmt.where(User.role == role_filter)
        count_stmt = count_stmt.where(User.role == role_filter)
    if status_filter:
        stmt = stmt.where(User.status == status_filter)
        count_stmt = count_stmt.where(User.status == status_filter)

    total = (await session.execute(count_stmt)).scalar_one()
    result = await session.execute(
        stmt.order_by(User.created_at.desc()).offset((page - 1) * size).limit(size)
    )
    rows = [(row.User, row.dept_name) for row in result]
    return rows, total


async def get_user_by_id(user_id: uuid.UUID, session: AsyncSession) -> User:
    """Get a user by ID. Raises UserNotFoundError if not found."""
    user = await session.get(User, user_id)
    if not user:
        raise UserNotFoundError(f"User {user_id} not found")
    return user


async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    session: AsyncSession,
) -> User:
    """Partial update of a user. Raises UserNotFoundError if not found."""
    user = await get_user_by_id(user_id, session)

    changed_fields = payload.model_fields_set

    # Determine effective role/dept after applying payload.
    effective_role = payload.role if "role" in changed_fields else user.role
    if effective_role in {UserRole.STUDENT, UserRole.ADMIN}:
        # Business rule: STUDENT/ADMIN never belongs to a department.
        effective_dept = None
    elif "dept_id" in changed_fields:
        effective_dept = payload.dept_id
    else:
        effective_dept = user.dept_id

    if "role" in changed_fields or "dept_id" in changed_fields:
        await _validate_dept_id(effective_dept, effective_role, session)

    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.role is not None:
        user.role = payload.role
    if payload.status is not None:
        user.status = payload.status
    if "dept_id" in changed_fields or "role" in changed_fields:
        user.dept_id = effective_dept
        user.current_dept_id = effective_dept
    if "student_id" in changed_fields:
        submitted_student_id = payload.student_id.strip() if isinstance(payload.student_id, str) else payload.student_id
        if effective_role != UserRole.STUDENT:
            if submitted_student_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={
                        "error_code": "VALIDATION_STUDENT_ID_FORBIDDEN",
                        "message": "Chỉ tài khoản sinh viên mới được phép có mã sinh viên.",
                        "status_code": 422,
                    },
                )
            user.student_id = None
        else:
            user.student_id = submitted_student_id
    if "role" in changed_fields and payload.role is not None and effective_role != UserRole.STUDENT:
        user.student_id = None

    user.updated_at = utc_now()

    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise UserAlreadyExistsError("Student ID already exists") from exc
    await session.refresh(user)
    return user

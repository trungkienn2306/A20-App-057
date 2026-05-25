"""
Auth dependencies — backward-compatible shim for Dev 1 endpoints.

Dev 2 endpoints use app.core.security.get_current_user (returns UserContext).
Dev 1 endpoints (auth.py) use this module's get_current_user (returns User ORM).

Both read the same UUID-based JWT claims.
"""

import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.db import get_session
from app.core.security import decode_access_token
from app.models.user import User
from app.models.enums import UserRole, UserStatus

_bearer_scheme = HTTPBearer(auto_error=True)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    """
    FastAPI dependency — validate Bearer token, perform a DB lookup, and
    return the active User ORM object.

    Unlike ``app.core.security.get_current_user`` (JWT-only, no DB hit),
    this implementation hits the database on every request to verify that
    the account still exists and has ACTIVE status.  Use this dependency
    for any endpoint that must react to account suspension or deletion
    without waiting for token expiry.

    Raises HTTP 401 on invalid/expired token or unknown user.
    Raises HTTP 403 if the account is not ACTIVE.
    """
    try:
        payload = decode_access_token(credentials.credentials)
        user_id_str: str | None = payload.get("sub") or payload.get("id")
        if user_id_str is None:
            raise _UNAUTHORIZED
        user_id = uuid.UUID(user_id_str)
    except (JWTError, ValueError):
        raise _UNAUTHORIZED

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        raise _UNAUTHORIZED

    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active",
        )

    return user


def require_roles(*roles: UserRole):
    """
    Dependency factory — guard endpoint to allowed roles.

    Usage::

        @router.get("/admin-only")
        async def view(user = Depends(require_roles(UserRole.ADMIN))):
            ...
    """

    async def _check(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: insufficient permissions",
            )
        return current_user

    return _check


def require_student_ownership(resource_owner_id: uuid.UUID):
    """
    Guard — students may only access their own resources.
    STAFF / APPROVER / ADMIN bypass this check.
    """

    async def _check(current_user: User = Depends(get_current_user)) -> User:
        if (
            current_user.role == UserRole.STUDENT
            and current_user.id != resource_owner_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: resource belongs to another student",
            )
        return current_user

    return _check

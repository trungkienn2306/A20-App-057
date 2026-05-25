from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.config import get_settings
from app.core.security import create_access_token, create_refresh_token, hash_password, verify_password
from app.models.user import User, UserRole, UserStatus
from app.schemas.auth import TokenResponse

settings = get_settings()


class AuthenticationError(Exception):
    """Raised when credentials are invalid."""


class AccountLockedError(Exception):
    """Raised when the account is locked."""


class UserAlreadyExistsError(Exception):
    """Raised when email or student_id already exists."""


async def authenticate_user(
    email: str,
    password: str,
    session: AsyncSession,
) -> User:
    """
    Look up user by email and verify password.

    Raises:
        AuthenticationError: credentials invalid or account inactive.
        AccountLockedError: account is LOCKED.
    """
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    # Constant-time path to prevent user enumeration
    if user is None:
        raise AuthenticationError("Invalid credentials")

    if user.status == UserStatus.LOCKED:
        raise AccountLockedError("Account is temporarily locked")

    if user.status == UserStatus.INACTIVE:
        raise AuthenticationError("Account is inactive")

    if not verify_password(password, user.hashed_password):
        raise AuthenticationError("Invalid credentials")

    return user


def issue_token_response(user: User) -> TokenResponse:
    """Generate access + refresh tokens for an authenticated user."""
    access_token = create_access_token(
        user_id=user.id,
        role=user.role.value,
        dept_id=user.current_dept_id or user.dept_id,
    )
    refresh_token = create_refresh_token(user_id=user.id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
    )


async def register_student(
    email: str,
    password: str,
    full_name: str,
    student_id: str | None,
    session: AsyncSession,
) -> User:
    """
    Tạo tài khoản sinh viên mới với role=STUDENT và status=ACTIVE.

    Raises:
        UserAlreadyExistsError: email hoặc student_id đã tồn tại (UNIQUE constraint).
    """
    new_user = User(
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name,
        student_id=student_id,
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(new_user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise UserAlreadyExistsError("An account with these credentials already exists") from exc
    await session.refresh(new_user)
    return new_user

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import create_access_token, decode_refresh_token
from app.models.user import User
from app.schemas.auth import (
    AccessTokenResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)
from app.services.auth_service import (
    AccountLockedError,
    AuthenticationError,
    UserAlreadyExistsError,
    authenticate_user,
    issue_token_response,
    register_student,
)
from app.services.redis_rate_limit import (
    is_locked_out,
    record_failed_attempt,
    reset_failed_attempts,
)

settings = get_settings()
router = APIRouter()


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản sinh viên mới",
    responses={
        409: {"description": "Email hoặc mã số sinh viên đã được đăng ký"},
        422: {"description": "Dữ liệu đầu vào không hợp lệ"},
    },
)
async def register(
    body: RegisterRequest,
    session: AsyncSession = Depends(get_session),
) -> RegisterResponse:
    """
    Đăng ký tài khoản sinh viên mới.

    - Role mặc định: **STUDENT**
    - Trạng thái: **ACTIVE** ngay sau đăng ký
    - Trả về **access_token** + **refresh_token** để đăng nhập ngay
    - `student_id` là tuỳ chọn
    """
    # Rate limit: dùng chung key với login để chống spam/enum
    if await is_locked_out(body.email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again later.",
        )

    try:
        user = await register_student(
            email=body.email,
            password=body.password,
            full_name=body.full_name,
            student_id=body.student_id,
            session=session,
        )
        await session.commit()
    except UserAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with these credentials already exists.",
        )

    tokens = issue_token_response(user)
    return RegisterResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type=tokens.token_type,
        expires_in=tokens.expires_in,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Login with email + password",
    responses={
        401: {"description": "Invalid credentials"},
        403: {"description": "Account locked or inactive"},
        429: {"description": "Too many failed attempts"},
    },
)
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    """
    Authenticate with email + password.

    - Returns **access_token** (30 min) and **refresh_token** (7 days).
    - Account locked for 15 min after 5 consecutive failures.
    """
    if await is_locked_out(body.email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Please try again in 15 minutes.",
        )

    try:
        user = await authenticate_user(body.email, body.password, session)
    except AccountLockedError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is locked. Contact your administrator.",
        )
    except AuthenticationError:
        await record_failed_attempt(body.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    await reset_failed_attempts(body.email)
    return issue_token_response(user)


@router.post(
    "/refresh",
    response_model=AccessTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh access token",
    responses={401: {"description": "Invalid or expired refresh token"}},
)
async def refresh_access_token(
    body: RefreshTokenRequest,
    session: AsyncSession = Depends(get_session),
) -> AccessTokenResponse:
    """Exchange a valid refresh token for a new access token."""
    invalid_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_refresh_token(body.refresh_token)
        user_id_str: str | None = payload.get("sub")
        if user_id_str is None:
            raise invalid_exc
        user_id = uuid.UUID(user_id_str)
    except (JWTError, ValueError):
        raise invalid_exc

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None or user.status.value != "ACTIVE":
        raise invalid_exc

    new_access_token = create_access_token(
        user_id=user.id,
        role=user.role.value,
        dept_id=user.current_dept_id or user.dept_id,
    )
    return AccessTokenResponse(
        access_token=new_access_token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_minutes * 60,
    )

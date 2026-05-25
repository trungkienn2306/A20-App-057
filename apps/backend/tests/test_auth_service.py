import uuid

import pytest
from sqlmodel import select

from app.core.security import decode_access_token, hash_password
from app.models.user import User, UserRole, UserStatus
from app.services.auth_service import (
    AccountLockedError,
    AuthenticationError,
    UserAlreadyExistsError,
    authenticate_user,
    issue_token_response,
    register_student,
)


@pytest.mark.anyio
async def test_authenticate_valid_user(session):
    user = User(
        email="student@example.com",
        hashed_password=hash_password("password123"),
        full_name="Test Student",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)

    result = await authenticate_user("student@example.com", "password123", session)
    assert result.email == "student@example.com"


@pytest.mark.anyio
async def test_authenticate_wrong_password(session):
    user = User(
        email="student2@example.com",
        hashed_password=hash_password("correct"),
        full_name="Test",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    await session.commit()

    with pytest.raises(AuthenticationError):
        await authenticate_user("student2@example.com", "wrong", session)


@pytest.mark.anyio
async def test_authenticate_nonexistent_user(session):
    with pytest.raises(AuthenticationError):
        await authenticate_user("nobody@example.com", "pass", session)


@pytest.mark.anyio
async def test_authenticate_locked_user(session):
    user = User(
        email="locked@example.com",
        hashed_password=hash_password("pass"),
        full_name="Locked",
        role=UserRole.STUDENT,
        status=UserStatus.LOCKED,
    )
    session.add(user)
    await session.commit()

    with pytest.raises(AccountLockedError):
        await authenticate_user("locked@example.com", "pass", session)


def test_issue_token_response_fields():
    user = User(
        id=uuid.uuid4(),
        email="x@x.com",
        hashed_password="h",
        full_name="X",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    resp = issue_token_response(user)
    assert resp.access_token
    assert resp.refresh_token
    assert resp.token_type == "bearer"
    assert resp.expires_in > 0


def test_issue_token_response_uses_current_department_for_staff_queue():
    home_dept_id = uuid.uuid4()
    active_dept_id = uuid.uuid4()
    user = User(
        id=uuid.uuid4(),
        email="staff@x.com",
        hashed_password="h",
        full_name="Staff",
        role=UserRole.STAFF,
        status=UserStatus.ACTIVE,
        dept_id=home_dept_id,
        current_dept_id=active_dept_id,
    )

    resp = issue_token_response(user)
    payload = decode_access_token(resp.access_token)

    assert payload["dept_id"] == str(active_dept_id)


@pytest.mark.anyio
async def test_refresh_token_uses_current_department_for_staff_queue(client, session):
    home_dept_id = uuid.uuid4()
    active_dept_id = uuid.uuid4()
    user = User(
        id=uuid.uuid4(),
        email="staff.refresh@x.com",
        hashed_password="h",
        full_name="Staff Refresh",
        role=UserRole.STAFF,
        status=UserStatus.ACTIVE,
        dept_id=home_dept_id,
        current_dept_id=active_dept_id,
    )
    session.add(user)
    await session.commit()

    tokens = issue_token_response(user)
    response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens.refresh_token},
    )

    assert response.status_code == 200
    payload = decode_access_token(response.json()["access_token"])
    assert payload["dept_id"] == str(active_dept_id)


# ─── Register student service tests ───────────────────────────────────────────


@pytest.mark.anyio
async def test_register_student_success(session):
    user = await register_student(
        email="new_sv@truong.edu.vn",
        password="StrongPass8",
        full_name="Nguyễn Văn A",
        student_id="20201234",
        session=session,
    )
    assert user.id is not None
    assert user.email == "new_sv@truong.edu.vn"
    assert user.full_name == "Nguyễn Văn A"
    assert user.student_id == "20201234"
    assert user.role == UserRole.STUDENT
    assert user.status == UserStatus.ACTIVE


@pytest.mark.anyio
async def test_register_student_without_student_id(session):
    user = await register_student(
        email="no_id@truong.edu.vn",
        password="StrongPass8",
        full_name="Trần Thị B",
        student_id=None,
        session=session,
    )
    assert user.id is not None
    assert user.student_id is None
    assert user.role == UserRole.STUDENT
    assert user.status == UserStatus.ACTIVE


@pytest.mark.anyio
async def test_register_student_duplicate_email(session):
    await register_student(
        email="dup@truong.edu.vn",
        password="StrongPass8",
        full_name="Người dùng 1",
        student_id=None,
        session=session,
    )
    with pytest.raises(UserAlreadyExistsError):
        await register_student(
            email="dup@truong.edu.vn",
            password="StrongPass8",
            full_name="Người dùng 2",
            student_id=None,
            session=session,
        )


@pytest.mark.anyio
async def test_register_student_duplicate_student_id(session):
    await register_student(
        email="sv_a@truong.edu.vn",
        password="StrongPass8",
        full_name="Sinh viên A",
        student_id="20209999",
        session=session,
    )
    with pytest.raises(UserAlreadyExistsError):
        await register_student(
            email="sv_b@truong.edu.vn",
            password="StrongPass8",
            full_name="Sinh viên B",
            student_id="20209999",
            session=session,
        )


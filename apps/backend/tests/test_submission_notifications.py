"""Regression tests for notifications created when a student submits a document."""

from __future__ import annotations

import io
import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.security import create_access_token
from app.models.department import Department
from app.models.document_type import DocumentType
from app.models.enums import DepartmentType, UserRole, UserStatus
from app.models.notification import Notification
from app.models.user import User

UPLOAD_URL = "/api/v1/documents/upload"
EFORM_URL = "/api/v1/documents/e-form"
FAKE_FILE_URL = "https://storage.test/documents/submission.pdf"


def _has_timezone_suffix(value: str) -> bool:
    return value.endswith("Z") or value.endswith("+00:00")


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, user.role.value, user.dept_id)
    return {"Authorization": f"Bearer {token}"}


async def _create_user(
    session: AsyncSession,
    *,
    email: str,
    role: UserRole,
    dept_id: uuid.UUID | None = None,
    current_dept_id: uuid.UUID | None = None,
) -> User:
    user = User(
        email=email,
        hashed_password="hashed",
        full_name=email.split("@", 1)[0],
        role=role,
        status=UserStatus.ACTIVE,
        dept_id=dept_id,
        current_dept_id=current_dept_id,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def _create_department(session: AsyncSession, *, code: str) -> Department:
    dept = Department(
        name=f"Department {code}",
        code=code,
        type=DepartmentType.OFFICE,
    )
    session.add(dept)
    await session.commit()
    await session.refresh(dept)
    return dept


async def _create_doc_type(
    session: AsyncSession,
    *,
    dept_id: uuid.UUID,
    allow_scan: bool = True,
    allow_eform: bool = True,
    workflow_configured: bool = True,
) -> DocumentType:
    doc_type = DocumentType(
        name=f"Doc Type {uuid.uuid4().hex[:8]}",
        description="notification regression test",
        sla_hours=24,
        allow_scan=allow_scan,
        allow_eform=allow_eform,
        workflow_steps=[
            {
                "step_order": 0,
                "dept_id": str(dept_id),
                "role_required": "STAFF",
                "ai_auto_route_capable": False,
            }
        ] if workflow_configured else [],
        form_schema={
            "fields": [
                {
                    "id": "reason",
                    "type": "SHORT_TEXT",
                    "label": "Lý do",
                    "required": True,
                }
            ]
        },
    )
    session.add(doc_type)
    await session.commit()
    await session.refresh(doc_type)
    return doc_type


async def _notification_user_ids(
    session: AsyncSession, *, document_id: str
) -> set[uuid.UUID]:
    result = await session.execute(
        select(Notification).where(Notification.doc_id == uuid.UUID(document_id))
    )
    return {row.user_id for row in result.scalars().all()}


@pytest.mark.anyio
async def test_upload_submission_notifies_handlers_and_admin(
    client,
    session: AsyncSession,
):
    target_dept = await _create_department(session, code=f"TARGET_{uuid.uuid4().hex[:6]}")
    other_dept = await _create_department(session, code=f"OTHER_{uuid.uuid4().hex[:6]}")
    student = await _create_user(
        session,
        email="student.upload@test.local",
        role=UserRole.STUDENT,
    )
    admin = await _create_user(
        session,
        email="admin.upload@test.local",
        role=UserRole.ADMIN,
    )
    staff = await _create_user(
        session,
        email="staff.upload@test.local",
        role=UserRole.STAFF,
        dept_id=target_dept.id,
    )
    approver = await _create_user(
        session,
        email="approver.upload@test.local",
        role=UserRole.APPROVER,
        current_dept_id=target_dept.id,
    )
    outsider = await _create_user(
        session,
        email="outsider.upload@test.local",
        role=UserRole.STAFF,
        dept_id=other_dept.id,
    )
    doc_type = await _create_doc_type(session, dept_id=target_dept.id)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=FAKE_FILE_URL,
    ):
        response = await client.post(
            UPLOAD_URL,
            headers=_auth_headers(student),
            data={"doc_type_id": str(doc_type.id)},
            files={
                "file": (
                    "submission.pdf",
                    io.BytesIO(b"%PDF-1.4 upload notification test"),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 202, response.text
    notified_user_ids = await _notification_user_ids(
        session,
        document_id=response.json()["document_id"],
    )

    assert student.id in notified_user_ids
    assert admin.id in notified_user_ids
    assert staff.id in notified_user_ids
    assert approver.id in notified_user_ids
    assert outsider.id not in notified_user_ids

    response = await client.get("/api/v1/notifications", headers=_auth_headers(student))
    assert response.status_code == 200
    assert _has_timezone_suffix(response.json()[0]["created_at"])


@pytest.mark.anyio
async def test_upload_submission_without_workflow_returns_422(client, session: AsyncSession):
    target_dept = await _create_department(session, code=f"TARGET_{uuid.uuid4().hex[:6]}")
    student = await _create_user(
        session,
        email="student.upload-no-workflow@test.local",
        role=UserRole.STUDENT,
    )
    doc_type = await _create_doc_type(
        session,
        dept_id=target_dept.id,
        workflow_configured=False,
    )

    response = await client.post(
        UPLOAD_URL,
        headers=_auth_headers(student),
        data={"doc_type_id": str(doc_type.id)},
        files={
            "file": (
                "submission.pdf",
                io.BytesIO(b"%PDF-1.4 upload workflow test"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_WORKFLOW_NOT_CONFIGURED"


@pytest.mark.anyio
async def test_upload_submission_inactive_document_type_returns_422(client, session: AsyncSession):
    target_dept = await _create_department(session, code=f"TARGET_{uuid.uuid4().hex[:6]}")
    student = await _create_user(
        session,
        email="student.upload-inactive@test.local",
        role=UserRole.STUDENT,
    )
    doc_type = await _create_doc_type(session, dept_id=target_dept.id)
    doc_type.is_active = False
    session.add(doc_type)
    await session.commit()

    response = await client.post(
        UPLOAD_URL,
        headers=_auth_headers(student),
        data={"doc_type_id": str(doc_type.id)},
        files={
            "file": (
                "submission.pdf",
                io.BytesIO(b"%PDF-1.4 inactive type test"),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_DOCUMENT_TYPE_UNAVAILABLE"


@pytest.mark.anyio
async def test_eform_submission_notifies_handlers_and_admin(
    client,
    session: AsyncSession,
):
    target_dept = await _create_department(session, code=f"TARGET_{uuid.uuid4().hex[:6]}")
    other_dept = await _create_department(session, code=f"OTHER_{uuid.uuid4().hex[:6]}")
    student = await _create_user(
        session,
        email="student.eform@test.local",
        role=UserRole.STUDENT,
    )
    admin = await _create_user(
        session,
        email="admin.eform@test.local",
        role=UserRole.ADMIN,
    )
    staff = await _create_user(
        session,
        email="staff.eform@test.local",
        role=UserRole.STAFF,
        dept_id=target_dept.id,
    )
    approver = await _create_user(
        session,
        email="approver.eform@test.local",
        role=UserRole.APPROVER,
        current_dept_id=target_dept.id,
    )
    outsider = await _create_user(
        session,
        email="outsider.eform@test.local",
        role=UserRole.APPROVER,
        dept_id=other_dept.id,
    )
    doc_type = await _create_doc_type(
        session,
        dept_id=target_dept.id,
        allow_scan=False,
        allow_eform=True,
    )

    response = await client.post(
        EFORM_URL,
        headers=_auth_headers(student),
        data={
            "doc_type_id": str(doc_type.id),
            "form_data": json.dumps({"reason": "Xin nghi hoc"}),
        },
    )

    assert response.status_code == 201, response.text
    notified_user_ids = await _notification_user_ids(
        session,
        document_id=response.json()["document_id"],
    )

    assert student.id in notified_user_ids
    assert admin.id in notified_user_ids
    assert staff.id in notified_user_ids
    assert approver.id in notified_user_ids
    assert outsider.id not in notified_user_ids

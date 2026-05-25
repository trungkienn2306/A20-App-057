"""Integration tests for POST /api/v1/documents/e-form (multipart flow)."""

from __future__ import annotations

import io
import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.security import create_access_token
from app.models.department import Department
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.enums import DepartmentType, SubmissionType, UserRole, UserStatus
from app.models.user import User

EFORM_URL = "/api/v1/documents/e-form"


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, user.role.value, user.dept_id)
    return {"Authorization": f"Bearer {token}"}


async def _create_student(session: AsyncSession, email: str = "student.eform@test.com") -> User:
    user = User(
        email=email,
        hashed_password="hashed",
        full_name="EForm Student",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def _create_document_type_with_file_field(
    session: AsyncSession,
    *,
    allow_multiple: bool = False,
    workflow_configured: bool = True,
) -> DocumentType:
    dept = Department(
        name=f"Office {uuid.uuid4().hex[:6]}",
        code=f"OFF_{uuid.uuid4().hex[:6]}",
        type=DepartmentType.OFFICE,
    )
    session.add(dept)
    await session.commit()
    await session.refresh(dept)

    doc_type = DocumentType(
        name=f"E-Form Type {uuid.uuid4().hex[:6]}",
        description="multipart e-form test",
        sla_hours=24,
        allow_scan=False,
        allow_eform=True,
        workflow_steps=[
            {
                "step_order": 0,
                "dept_id": str(dept.id),
                "role_required": "STAFF",
                "ai_auto_route_capable": False,
            }
        ] if workflow_configured else [],
        form_schema={
            "fields": [
                {
                    "id": "full_name",
                    "type": "SHORT_TEXT",
                    "label": "Họ và tên",
                    "required": True,
                },
                {
                    "id": "student_letter",
                    "type": "FILE_UPLOAD",
                    "label": "Đơn xác nhận",
                    "required": True,
                    "allow_multiple": allow_multiple,
                },
            ]
        },
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    session.add(doc_type)
    await session.commit()
    await session.refresh(doc_type)
    return doc_type


@pytest.mark.anyio
async def test_submit_eform_multipart_maps_uploaded_file_to_form_data_url(
    client,
    session: AsyncSession,
):
    student = await _create_student(session)
    doc_type = await _create_document_type_with_file_field(session)
    fake_file_url = "https://storage.test/documents/student_letter.pdf"

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=fake_file_url,
    ) as mock_upload:
        response = await client.post(
            EFORM_URL,
            headers=_auth_headers(student),
            data={
                "doc_type_id": str(doc_type.id),
                "form_data": json.dumps({"full_name": "Nguyen Van A"}),
            },
            files={
                "file__student_letter": (
                    "student_letter.pdf",
                    io.BytesIO(b"%PDF-1.4 multipart test"),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "ROUTED_STEP_0"
    assert mock_upload.await_count == 1

    doc_id = uuid.UUID(body["document_id"])
    result = await session.execute(select(Document).where(Document.id == doc_id))
    saved_doc = result.scalar_one_or_none()
    assert saved_doc is not None
    assert saved_doc.submission_type == SubmissionType.EFORM
    assert saved_doc.form_data is not None
    assert saved_doc.form_data["full_name"] == "Nguyen Van A"
    assert saved_doc.form_data["student_letter"] == fake_file_url


@pytest.mark.anyio
async def test_submit_eform_missing_required_file_returns_422(client, session: AsyncSession):
    student = await _create_student(session, email="missing.file@test.com")
    doc_type = await _create_document_type_with_file_field(session)

    response = await client.post(
        EFORM_URL,
        headers=_auth_headers(student),
        data={
            "doc_type_id": str(doc_type.id),
            "form_data": json.dumps({"full_name": "Nguyen Van A"}),
        },
    )

    assert response.status_code == 422
    result = await session.execute(select(Document))
    assert result.scalars().all() == []


@pytest.mark.anyio
async def test_submit_eform_without_workflow_returns_422(client, session: AsyncSession):
    student = await _create_student(session, email="missing.workflow@test.com")
    doc_type = await _create_document_type_with_file_field(
        session,
        workflow_configured=False,
    )

    response = await client.post(
        EFORM_URL,
        headers=_auth_headers(student),
        data={
            "doc_type_id": str(doc_type.id),
            "form_data": json.dumps({"full_name": "Nguyen Van A"}),
        },
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_WORKFLOW_NOT_CONFIGURED"
    result = await session.execute(select(Document))
    assert result.scalars().all() == []


@pytest.mark.anyio
async def test_submit_eform_inactive_document_type_returns_422(client, session: AsyncSession):
    student = await _create_student(session, email="inactive.workflow@test.com")
    doc_type = await _create_document_type_with_file_field(session)
    doc_type.is_active = False
    session.add(doc_type)
    await session.commit()

    response = await client.post(
        EFORM_URL,
        headers=_auth_headers(student),
        data={
            "doc_type_id": str(doc_type.id),
            "form_data": json.dumps({"full_name": "Nguyen Van A"}),
        },
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_DOCUMENT_TYPE_UNAVAILABLE"
    result = await session.execute(select(Document))
    assert result.scalars().all() == []


@pytest.mark.anyio
async def test_submit_eform_ignores_client_supplied_file_url(client, session: AsyncSession):
    student = await _create_student(session, email="forged.file@test.com")
    doc_type = await _create_document_type_with_file_field(session)

    response = await client.post(
        EFORM_URL,
        headers=_auth_headers(student),
        data={
            "doc_type_id": str(doc_type.id),
            "form_data": json.dumps(
                {
                    "full_name": "Nguyen Van A",
                    "student_letter": "https://storage.test/private/other.pdf",
                }
            ),
        },
    )

    assert response.status_code == 422
    result = await session.execute(select(Document))
    assert result.scalars().all() == []


@pytest.mark.anyio
async def test_submit_eform_cleans_up_uploaded_files_when_persist_fails(
    client,
    session: AsyncSession,
):
    student = await _create_student(session, email="cleanup@test.com")
    doc_type = await _create_document_type_with_file_field(session)
    fake_file_url = "https://storage.test/documents/to-cleanup.pdf"

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=fake_file_url,
    ), patch(
        "app.api.v1.documents.StorageService.delete_file",
        new_callable=AsyncMock,
    ) as mock_delete, patch.object(
        session,
        "commit",
        new=AsyncMock(side_effect=RuntimeError("db down")),
    ):
        response = await client.post(
            EFORM_URL,
            headers=_auth_headers(student),
            data={
                "doc_type_id": str(doc_type.id),
                "form_data": json.dumps({"full_name": "Nguyen Van A"}),
            },
            files={
                "file__student_letter": (
                    "student_letter.pdf",
                    io.BytesIO(b"%PDF-1.4 multipart cleanup"),
                    "application/pdf",
                )
            },
        )

    assert response.status_code == 500
    mock_delete.assert_awaited_once_with(fake_file_url)


@pytest.mark.anyio
async def test_submit_eform_multi_file_field_saves_array_urls(
    client,
    session: AsyncSession,
):
    student = await _create_student(session, email="multi.files@test.com")
    doc_type = await _create_document_type_with_file_field(session, allow_multiple=True)
    fake_urls = [
        "https://storage.test/documents/student_letter_1.pdf",
        "https://storage.test/documents/student_letter_2.pdf",
    ]

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        side_effect=fake_urls,
    ) as mock_upload:
        response = await client.post(
            EFORM_URL,
            headers=_auth_headers(student),
            data={
                "doc_type_id": str(doc_type.id),
                "form_data": json.dumps({"full_name": "Nguyen Van A"}),
            },
            files=[
                (
                    "file__student_letter",
                    ("student_letter_1.pdf", io.BytesIO(b"%PDF-1"), "application/pdf"),
                ),
                (
                    "file__student_letter",
                    ("student_letter_2.pdf", io.BytesIO(b"%PDF-2"), "application/pdf"),
                ),
            ],
        )

    assert response.status_code == 201, response.text
    assert mock_upload.await_count == 2

    doc_id = uuid.UUID(response.json()["document_id"])
    result = await session.execute(select(Document).where(Document.id == doc_id))
    saved_doc = result.scalar_one_or_none()
    assert saved_doc is not None
    assert saved_doc.form_data is not None
    assert saved_doc.form_data["student_letter"] == fake_urls


@pytest.mark.anyio
async def test_submit_eform_rejects_multiple_files_for_single_mode(client, session: AsyncSession):
    student = await _create_student(session, email="single.only@test.com")
    doc_type = await _create_document_type_with_file_field(session, allow_multiple=False)

    response = await client.post(
        EFORM_URL,
        headers=_auth_headers(student),
        data={
            "doc_type_id": str(doc_type.id),
            "form_data": json.dumps({"full_name": "Nguyen Van A"}),
        },
        files=[
            (
                "file__student_letter",
                ("student_letter_1.pdf", io.BytesIO(b"%PDF-1"), "application/pdf"),
            ),
            (
                "file__student_letter",
                ("student_letter_2.pdf", io.BytesIO(b"%PDF-2"), "application/pdf"),
            ),
        ],
    )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_submit_eform_closes_uploaded_handles_when_read_fails(client, session: AsyncSession):
    student = await _create_student(session, email="close.handles@test.com")
    doc_type = await _create_document_type_with_file_field(session, allow_multiple=True)

    with patch(
        "app.api.v1.documents._read_with_size_limit",
        new=AsyncMock(side_effect=HTTPException(status_code=413, detail="too large")),
    ), patch(
        "app.api.v1.documents._close_multipart_files",
        new=AsyncMock(),
    ) as mock_close:
        response = await client.post(
            EFORM_URL,
            headers=_auth_headers(student),
            data={
                "doc_type_id": str(doc_type.id),
                "form_data": json.dumps({"full_name": "Nguyen Van A"}),
            },
            files=[
                (
                    "file__student_letter",
                    ("student_letter_1.pdf", io.BytesIO(b"%PDF-1"), "application/pdf"),
                ),
                (
                    "file__student_letter",
                    ("student_letter_2.pdf", io.BytesIO(b"%PDF-2"), "application/pdf"),
                ),
            ],
        )

    assert response.status_code == 413
    mock_close.assert_awaited_once()

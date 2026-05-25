"""Integration tests for POST /api/v1/documents/upload."""

import io
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.security import create_access_token
from app.models.document import Document
from app.models.user import User, UserRole, UserStatus
from app.schemas.document import DocumentStatus
from app.services.storage_service import FileTooLargeError, InvalidContentTypeError
from tests.conftest import create_department, create_document_type

UPLOAD_URL = "/api/v1/documents/upload"
FAKE_FILE_URL = "http://localhost:9000/ai20k-documents/documents/1/20260413_fake.pdf"


def _make_pdf_file(size: int = 512) -> tuple[str, bytes, str]:
    return ("test.pdf", b"%PDF" + b"x" * size, "application/pdf")


async def _create_student(session: AsyncSession, email: str = "student@test.com") -> User:
    user = User(
        email=email,
        hashed_password="hashed",
        full_name="Test Student",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def _create_upload_context(session: AsyncSession, email: str = "student@test.com"):
    student = await _create_student(session, email=email)
    suffix = uuid.uuid4().hex[:8]
    dept = await create_department(session, code=f"UP_{suffix}")
    doc_type = await create_document_type(session, dept.id, name=f"Upload {suffix}")
    doc_type.sample_markdown_url = f"samples/{suffix}.pdf"
    doc_type.sample_status = "READY"
    session.add(doc_type)
    await session.commit()
    await session.refresh(doc_type)
    return student, doc_type


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, user.role.value, user.dept_id)
    return {"Authorization": f"Bearer {token}"}


def _upload_data(doc_type_id: uuid.UUID) -> dict[str, str]:
    return {"doc_type_id": str(doc_type_id)}


@pytest.mark.anyio
async def test_upload_valid_pdf_returns_202(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=FAKE_FILE_URL,
    ), patch(
        "app.api.v1.documents.StorageService.delete_file",
        new_callable=AsyncMock,
    ) as mock_delete, patch(
        "app.api.v1.documents.Celery.send_task",
        MagicMock(),
    ):
        filename, content, content_type = _make_pdf_file()
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": (filename, io.BytesIO(content), content_type)},
            headers=_auth_headers(student),
        )

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == DocumentStatus.PENDING_AI
    assert "document_id" in body
    assert body["file_url"] == FAKE_FILE_URL
    mock_delete.assert_not_called()


@pytest.mark.anyio
async def test_upload_creates_document_record_in_db(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=FAKE_FILE_URL,
    ), patch(
        "app.api.v1.documents.Celery.send_task",
        MagicMock(),
    ):
        filename, content, content_type = _make_pdf_file()
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": (filename, io.BytesIO(content), content_type)},
            headers=_auth_headers(student),
        )

    assert response.status_code == 202
    doc_id = uuid.UUID(response.json()["document_id"])

    result = await session.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    assert doc is not None
    assert doc.status == DocumentStatus.PENDING_AI
    assert doc.student_id == student.id
    assert doc.file_url == FAKE_FILE_URL


@pytest.mark.anyio
async def test_upload_enqueues_job_with_correct_document_id(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)
    mock_send_task = MagicMock()

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=FAKE_FILE_URL,
    ), patch(
        "app.api.v1.documents.Celery.send_task",
        mock_send_task,
    ):
        filename, content, content_type = _make_pdf_file()
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": (filename, io.BytesIO(content), content_type)},
            headers=_auth_headers(student),
        )

    assert response.status_code == 202
    doc_id = uuid.UUID(response.json()["document_id"])
    mock_send_task.assert_called_once()
    args = mock_send_task.call_args.kwargs["args"]
    assert mock_send_task.call_args.args[0] == "ai_worker.verify_document"
    assert args[0] == str(doc_id)
    assert args[1] == "documents/1/20260413_fake.pdf"
    assert args[2] == doc_type.sample_markdown_url


@pytest.mark.anyio
async def test_upload_without_token_returns_401_or_403(client):
    filename, content, content_type = _make_pdf_file()
    response = await client.post(
        UPLOAD_URL,
        data={"doc_type_id": str(uuid.uuid4())},
        files={"file": (filename, io.BytesIO(content), content_type)},
    )
    assert response.status_code in (401, 403)


@pytest.mark.anyio
async def test_upload_invalid_content_type_returns_422(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        side_effect=InvalidContentTypeError("exe not allowed"),
    ):
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": ("virus.exe", io.BytesIO(b"bad"), "application/octet-stream")},
            headers=_auth_headers(student),
        )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_upload_file_too_large_returns_413(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        side_effect=FileTooLargeError("file too large"),
    ):
        filename, content, content_type = _make_pdf_file()
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": (filename, io.BytesIO(content), content_type)},
            headers=_auth_headers(student),
        )

    assert response.status_code == 413


@pytest.mark.anyio
async def test_upload_dispatch_failure_returns_500_and_deletes_object(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=FAKE_FILE_URL,
    ), patch(
        "app.api.v1.documents.StorageService.delete_file",
        new_callable=AsyncMock,
    ) as mock_delete, patch(
        "app.api.v1.documents.Celery.send_task",
        MagicMock(side_effect=RuntimeError("redis down")),
    ):
        filename, content, content_type = _make_pdf_file()
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": (filename, io.BytesIO(content), content_type)},
            headers=_auth_headers(student),
        )

    assert response.status_code == 500
    mock_delete.assert_awaited_once_with(FAKE_FILE_URL)


@pytest.mark.anyio
async def test_upload_without_ready_sample_saves_manual_review_document(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)
    doc_type.sample_markdown_url = None
    doc_type.sample_status = "NONE"
    session.add(doc_type)
    await session.commit()
    mock_send_task = MagicMock()

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=FAKE_FILE_URL,
    ), patch(
        "app.api.v1.documents.StorageService.delete_file",
        new_callable=AsyncMock,
    ) as mock_delete, patch(
        "app.api.v1.documents.Celery.send_task",
        mock_send_task,
    ):
        filename, content, content_type = _make_pdf_file()
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": (filename, io.BytesIO(content), content_type)},
            headers=_auth_headers(student),
        )

    assert response.status_code == 202
    assert response.json()["status"] == DocumentStatus.PENDING_REVIEW_MANUAL
    mock_send_task.assert_not_called()
    mock_delete.assert_not_called()
    result = await session.execute(select(Document))
    saved_docs = result.scalars().all()
    assert len(saved_docs) == 1
    assert saved_docs[0].status == DocumentStatus.PENDING_REVIEW_MANUAL


@pytest.mark.anyio
async def test_upload_db_failure_returns_500_and_deletes_object(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
        return_value=FAKE_FILE_URL,
    ), patch(
        "app.api.v1.documents.StorageService.delete_file",
        new_callable=AsyncMock,
    ) as mock_delete, patch.object(
        session,
        "flush",
        new=AsyncMock(side_effect=RuntimeError("db down")),
    ):
        filename, content, content_type = _make_pdf_file()
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": (filename, io.BytesIO(content), content_type)},
            headers=_auth_headers(student),
        )

    assert response.status_code == 500
    mock_delete.assert_awaited_once_with(FAKE_FILE_URL)
    result = await session.execute(select(Document))
    assert result.scalars().all() == []


@pytest.mark.anyio
async def test_upload_file_over_limit_rejected_during_streaming(client, session: AsyncSession):
    student, doc_type = await _create_upload_context(session, email="stream@test.com")
    big_content = b"x" * (10 * 1024 * 1024 + 1)

    with patch(
        "app.api.v1.documents.StorageService.upload_file",
        new_callable=AsyncMock,
    ) as mock_upload:
        response = await client.post(
            UPLOAD_URL,
            data=_upload_data(doc_type.id),
            files={"file": ("big.pdf", io.BytesIO(big_content), "application/pdf")},
            headers=_auth_headers(student),
        )

    assert response.status_code == 413
    mock_upload.assert_not_called()

"""Integration tests for student document read endpoints."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.user import User, UserRole, UserStatus
from app.schemas.document import DocumentStatus
from tests.conftest import create_department, create_document, create_document_type


def _has_timezone_suffix(value: str) -> bool:
    return value.endswith("Z") or value.endswith("+00:00")


async def _create_student(session: AsyncSession, email: str) -> User:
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


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, user.role.value, user.dept_id)
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.anyio
async def test_list_documents_returns_paginated_envelope(client, session: AsyncSession):
    student = await _create_student(session, "student1@test.com")
    dept = await create_department(session, code="DOC_LIST")
    doc_type = await create_document_type(session, dept.id)
    await create_document(session, student.id, doc_type.id, dept.id, DocumentStatus.PENDING_AI)
    await create_document(session, student.id, doc_type.id, dept.id, DocumentStatus.APPROVED_FINAL)

    response = await client.get(
        "/api/v1/documents/my",
        headers=_auth_headers(student),
        params={"page": 1, "size": 10},
        follow_redirects=False,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert body["size"] == 10
    assert len(body["items"]) == 2
    assert body["items"][0]["document_type_name"]
    assert _has_timezone_suffix(body["items"][0]["created_at"])
    assert _has_timezone_suffix(body["items"][0]["updated_at"])


@pytest.mark.anyio
async def test_get_document_detail_returns_spec_shape(client, session: AsyncSession):
    student = await _create_student(session, "student2@test.com")
    dept = await create_department(session, code="DOC_DETAIL")
    doc_type = await create_document_type(session, dept.id)
    doc = await create_document(session, student.id, doc_type.id, dept.id, DocumentStatus.PENDING_AI)

    response = await client.get(
        f"/api/v1/documents/{doc.id}",
        headers=_auth_headers(student),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(doc.id)
    assert body["doc_type_name"] == doc_type.name
    assert body["workflow_progress"]["current_step"] == 0
    assert body["workflow_progress"]["current_dept_name"] == dept.name
    assert body["routing_history"] == []
    assert body["ai_analysis"] is None
    assert _has_timezone_suffix(body["created_at"])


@pytest.mark.anyio
async def test_get_document_detail_blocks_other_student(client, session: AsyncSession):
    owner = await _create_student(session, "student3@test.com")
    other = await _create_student(session, "student4@test.com")
    dept = await create_department(session, code="DOC_IDOR")
    doc_type = await create_document_type(session, dept.id)
    doc = await create_document(session, owner.id, doc_type.id, dept.id, DocumentStatus.PENDING_AI)

    response = await client.get(
        f"/api/v1/documents/{doc.id}",
        headers=_auth_headers(other),
    )

    assert response.status_code == 403

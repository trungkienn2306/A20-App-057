from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.department import Department
from app.models.document_type import DocumentType
from app.models.enums import DepartmentType as DepartmentKind


async def _create_department(session: AsyncSession) -> Department:
    dept = Department(
        name=f"Department {uuid.uuid4().hex[:6]}",
        code=f"DPT_{uuid.uuid4().hex[:6]}",
        type=DepartmentKind.OFFICE,
    )
    session.add(dept)
    await session.commit()
    await session.refresh(dept)
    return dept


async def _create_doc_type(
    session: AsyncSession,
    *,
    name: str,
    workflow_steps: list[dict],
    is_active: bool = True,
) -> DocumentType:
    doc_type = DocumentType(
        name=name,
        sla_hours=24,
        is_active=is_active,
        allow_eform=True,
        workflow_steps=workflow_steps,
        form_schema={"fields": []},
    )
    session.add(doc_type)
    await session.commit()
    await session.refresh(doc_type)
    return doc_type


@pytest.mark.asyncio
async def test_public_list_includes_document_types_without_workflow(
    client: AsyncClient,
    session: AsyncSession,
):
    dept = await _create_department(session)
    visible = await _create_doc_type(
        session,
        name="Configured Type",
        workflow_steps=[{"step_index": 0, "dept_id": str(dept.id), "role": "STAFF"}],
    )
    draft = await _create_doc_type(session, name="Draft Type", workflow_steps=[])

    response = await client.get("/api/v1/document-types")

    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["items"]}
    assert str(visible.id) in ids
    assert str(draft.id) in ids


@pytest.mark.asyncio
async def test_public_detail_includes_document_type_without_workflow(
    client: AsyncClient,
    session: AsyncSession,
):
    draft = await _create_doc_type(session, name="Draft Type", workflow_steps=[])

    response = await client.get(f"/api/v1/document-types/{draft.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(draft.id)


@pytest.mark.asyncio
async def test_eform_schema_includes_document_type_without_workflow(
    client: AsyncClient,
    session: AsyncSession,
    student_headers: dict,
):
    draft = await _create_doc_type(session, name="Draft Type", workflow_steps=[])

    response = await client.get(
        f"/api/v1/documents/e-form/schema/{draft.id}",
        headers=student_headers,
    )

    assert response.status_code == 200
    assert response.json()["doc_type_id"] == str(draft.id)

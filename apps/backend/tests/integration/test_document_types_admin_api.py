from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_type import DocumentType


async def _create_doc_type(
    session: AsyncSession,
    *,
    name: str,
    workflow_steps: list[dict],
) -> DocumentType:
    doc_type = DocumentType(
        name=name,
        sla_hours=24,
        is_active=True,
        allow_eform=True,
        workflow_steps=workflow_steps,
        form_schema={"fields": []},
    )
    session.add(doc_type)
    await session.commit()
    await session.refresh(doc_type)
    return doc_type


@pytest.mark.asyncio
async def test_admin_list_includes_document_types_without_workflow(
    client: AsyncClient,
    session: AsyncSession,
    admin_headers: dict,
):
    draft = await _create_doc_type(
        session,
        name=f"Draft Type {uuid.uuid4().hex[:6]}",
        workflow_steps=[],
    )

    response = await client.get("/api/v1/admin/document-types", headers=admin_headers)

    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["items"]}
    assert str(draft.id) in ids

"""
DocumentType service — business logic for document type and workflow builder.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.exceptions.domain import (
    DuplicateResourceException,
    NotFoundException,
    WorkflowValidationException,
)
from app.models.document_type import DocumentType
from app.schemas.document_type import (
    DocumentTypeCreate,
    DocumentTypeUpdate,
    WorkflowUpdateRequest,
)
from app.services.department_service import get_departments_by_ids


async def create_document_type(
    payload: DocumentTypeCreate,
    session: AsyncSession,
) -> DocumentType:
    # Validate all dept_ids in workflow_steps exist in DB
    await _validate_workflow_dept_ids(
        [s.dept_id for s in payload.workflow_steps], session
    )

    doc_type = DocumentType(
        name=payload.name,
        description=payload.description,
        sla_hours=payload.sla_hours,
        is_active=payload.is_active,
        allow_scan=payload.allow_scan,
        allow_eform=payload.allow_eform,
        workflow_steps=[_serialize_step(s.model_dump()) for s in payload.workflow_steps],
        form_schema=payload.form_schema,
        required_fields=payload.required_fields,
    )
    session.add(doc_type)
    try:
        await session.commit()
        await session.refresh(doc_type)
    except IntegrityError:
        await session.rollback()
        raise DuplicateResourceException("Loại đơn", "name")
    return doc_type


async def list_document_types(
    session: AsyncSession,
    page: int = 1,
    size: int = 50,
) -> Tuple[List[DocumentType], int]:
    stmt = select(DocumentType).offset((page - 1) * size).limit(size)
    result = await session.execute(stmt)
    items = list(result.scalars().all())

    count_result = await session.execute(
        select(func.count()).select_from(DocumentType)
    )
    total = count_result.scalar_one()
    return items, total


async def list_public_document_types(
    session: AsyncSession,
    page: int = 1,
    size: int = 50,
) -> Tuple[List[DocumentType], int]:
    stmt = _public_document_type_stmt().offset((page - 1) * size).limit(size)
    result = await session.execute(stmt)
    items = list(result.scalars().all())

    count_result = await session.execute(
        select(func.count()).select_from(DocumentType).where(*_public_document_type_filters())
    )
    total = count_result.scalar_one()
    return items, total


async def get_document_type(doc_type_id: uuid.UUID, session: AsyncSession) -> DocumentType:
    doc_type = await session.get(DocumentType, doc_type_id)
    if not doc_type:
        raise NotFoundException("Loại đơn")
    return doc_type


async def get_public_document_type(
    doc_type_id: uuid.UUID,
    session: AsyncSession,
) -> DocumentType:
    result = await session.execute(
        _public_document_type_stmt().where(DocumentType.id == doc_type_id)
    )
    doc_type = result.scalar_one_or_none()
    if not doc_type:
        raise NotFoundException("Loại đơn")
    return doc_type


async def update_document_type(
    doc_type_id: uuid.UUID,
    payload: DocumentTypeUpdate,
    session: AsyncSession,
) -> DocumentType:
    doc_type = await get_document_type(doc_type_id, session)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(doc_type, field, value)
    session.add(doc_type)
    try:
        await session.commit()
        await session.refresh(doc_type)
    except IntegrityError:
        await session.rollback()
        raise DuplicateResourceException("Loại đơn", "name")
    return doc_type


async def update_workflow(
    doc_type_id: uuid.UUID,
    payload: WorkflowUpdateRequest,
    session: AsyncSession,
) -> DocumentType:
    """
    Update only the workflow_steps of a document type.

    Validation:
    1. workflow_steps must NOT be empty (enforced by Pydantic schema)
    2. step_order must be sequential (enforced by Pydantic model_validator)
    3. Every dept_id must exist in the departments table (checked here against DB)
    """
    doc_type = await get_document_type(doc_type_id, session)

    await _validate_workflow_dept_ids(
        [s.dept_id for s in payload.workflow_steps], session
    )

    doc_type.workflow_steps = [_serialize_step(s.model_dump()) for s in payload.workflow_steps]
    session.add(doc_type)
    await session.commit()
    await session.refresh(doc_type)
    return doc_type


async def update_sample_markdown(
    doc_type_id: uuid.UUID,
    sample_markdown: Optional[str],
    sample_markdown_url: Optional[str],
    sample_status: str,
    session: AsyncSession,
) -> DocumentType:
    doc_type = await get_document_type(doc_type_id, session)
    if sample_markdown is not None:
        doc_type.sample_markdown = sample_markdown
    if sample_markdown_url is not None:
        doc_type.sample_markdown_url = sample_markdown_url
    doc_type.sample_status = sample_status
    session.add(doc_type)
    await session.commit()
    await session.refresh(doc_type)
    return doc_type


async def get_form_schema(
    doc_type_id: uuid.UUID,
    session: AsyncSession,
) -> Dict[str, Any]:
    """
    Return the form_schema for the E-Form renderer.

    Raises:
        NotFoundException: if doc_type doesn't exist.
        WorkflowValidationException: if doc_type does not allow E-Form submissions.
    """
    doc_type = await get_public_document_type(doc_type_id, session)

    if not getattr(doc_type, "allow_eform", True):
        raise WorkflowValidationException(
            f"Loại đơn '{doc_type.name}' không hỗ trợ nộp qua biểu mẫu điện tử."
        )

    schema = getattr(doc_type, "form_schema", None) or {}
    return {
        "doc_type_id": str(doc_type_id),
        "doc_type_name": doc_type.name,
        "form_schema": schema,
    }


# ── Private helpers ───────────────────────────────────────────────────────────

def _public_document_type_filters() -> Tuple[Any, ...]:
    return (DocumentType.is_active.is_(True),)


def _public_document_type_stmt():
    return select(DocumentType).where(*_public_document_type_filters())


async def _validate_workflow_dept_ids(
    dept_ids: List[uuid.UUID],
    session: AsyncSession,
) -> None:
    """Raise WorkflowValidationException if any dept_id does not exist."""
    existing_ids = await get_departments_by_ids(dept_ids, session)
    existing_set = {str(eid) for eid in existing_ids}
    missing = [str(did) for did in dept_ids if str(did) not in existing_set]
    if missing:
        raise WorkflowValidationException(
            f"Phòng ban không tồn tại: {', '.join(missing)}. "
            "Vui lòng tạo phòng ban trước khi cấu hình luồng."
        )


def _serialize_step(step_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Convert UUID values to strings for JSONB storage."""
    return {
        k: str(v) if isinstance(v, uuid.UUID) else v
        for k, v in step_dict.items()
    }

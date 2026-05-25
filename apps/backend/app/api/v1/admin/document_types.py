"""
Admin — Document Types API router.

Protected: ADMIN role required.
Includes the N-step Workflow Builder endpoint.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.core.config import get_settings
from app.core.security import require_admin, verify_internal_api_key
from app.core.db import get_session
from app.schemas.common import PaginatedResponse
from app.schemas.document_type import (
    DocumentTypeCreate,
    DocumentTypeRead,
    DocumentTypeUpdate,
    SampleUploadResponse,
    WorkflowUpdateRequest,
)
from app.services import document_type_service
from app.services.storage_service import StorageService

router = APIRouter(prefix="/admin/document-types")
internal_router = APIRouter(prefix="/internal/doc-types")


@router.post("", response_model=DocumentTypeRead, status_code=status.HTTP_201_CREATED)
async def create_document_type(
    payload: DocumentTypeCreate,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """
    Create a new document type with initial workflow configuration.

    Validation:
    - workflow_steps must have at least 1 step
    - All dept_id values must exist in departments table
    - ai_auto_route_capable flag is stored for Phase 2 readiness
    """
    return await document_type_service.create_document_type(payload, session)


@router.get("", response_model=PaginatedResponse[DocumentTypeRead])
async def list_document_types(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """List all document types."""
    items, total = await document_type_service.list_document_types(session, page, size)
    return PaginatedResponse.build(
        items=[DocumentTypeRead.model_validate(d) for d in items],
        total=total,
        page=page,
        size=size,
    )


@router.get("/{doc_type_id}", response_model=DocumentTypeRead)
async def get_document_type(
    doc_type_id: uuid.UUID,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Get a document type by ID including its workflow steps."""
    return await document_type_service.get_document_type(doc_type_id, session)


@router.put("/{doc_type_id}", response_model=DocumentTypeRead)
async def update_document_type(
    doc_type_id: uuid.UUID,
    payload: DocumentTypeUpdate,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Update document type metadata (name, sla_hours, required_fields)."""
    return await document_type_service.update_document_type(doc_type_id, payload, session)


@router.put("/{doc_type_id}/workflow", response_model=DocumentTypeRead)
async def update_workflow(
    doc_type_id: uuid.UUID,
    payload: WorkflowUpdateRequest,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """
    Update the N-step workflow routing configuration for a document type.

    Rules (SRS DOC-WF-03):
    - workflow_steps must NOT be empty (minimum 1 step)
    - step_order must be sequential starting from 0
    - Every dept_id must exist in the departments table
    - ai_auto_route_capable flag is stored and ready for Phase 2 AI routing

    Example body:
    {
      "workflow_steps": [
        {"step_order": 0, "dept_id": "uuid-yt", "ai_auto_route_capable": false},
        {"step_order": 1, "dept_id": "uuid-ctsv", "ai_auto_route_capable": false}
      ]
    }
    """
    return await document_type_service.update_workflow(doc_type_id, payload, session)


@router.get("/{doc_type_id}/sample/url")
async def get_sample_presigned_url(
    doc_type_id: uuid.UUID,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Trả về presigned URL để xem file mẫu đã upload."""
    doc_type = await document_type_service.get_document_type(doc_type_id, session)
    if not doc_type.sample_markdown_url:
        raise HTTPException(status_code=404, detail="Chưa có file mẫu")
    settings = get_settings()
    full_url = f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/{doc_type.sample_markdown_url}"
    storage = StorageService()
    presigned = await storage.generate_presigned_url(full_url, expires_in=600)
    return {"url": presigned}


@router.delete("/{doc_type_id}/sample", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sample_file(
    doc_type_id: uuid.UUID,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Xóa file mẫu: xóa trên MinIO và reset trạng thái trong DB."""
    doc_type = await document_type_service.get_document_type(doc_type_id, session)
    if doc_type.sample_markdown_url:
        settings = get_settings()
        full_url = f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/{doc_type.sample_markdown_url}"
        try:
            await StorageService().delete_file(full_url)
        except Exception:
            pass
    await document_type_service.update_sample_markdown(
        doc_type_id=doc_type_id,
        sample_markdown=None,
        sample_markdown_url=None,
        sample_status="NONE",
        session=session,
    )


@router.post("/{doc_type_id}/sample", response_model=SampleUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_sample_file(
    doc_type_id: uuid.UUID,
    file: UploadFile = File(...),
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """
    Admin uploads a filled sample form (PDF/image).
    File is saved to MinIO, then Celery task processes it to Markdown.
    """
    content = await file.read()
    storage = StorageService()
    s3_url = await storage.upload_file(
        file_content=content,
        filename=file.filename or "sample.pdf",
        content_type=file.content_type or "application/pdf",
        student_id=doc_type_id,
    )
    # Strip the base URL to get just the S3 key
    settings = get_settings()
    prefix = f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/"
    s3_key = s3_url[len(prefix):] if s3_url.startswith(prefix) else s3_url

    # Lưu s3_key ngay để "Xem mẫu" dùng được ngay cả khi Celery chưa xong
    await document_type_service.update_sample_markdown(
        doc_type_id=doc_type_id,
        sample_markdown=None,
        sample_markdown_url=s3_key,
        sample_status="PROCESSING",
        session=session,
    )

    # Dispatch Celery task
    from celery import Celery
    celery_app = Celery(broker=settings.redis_url)
    celery_app.send_task(
        "ai_worker.process_sample",
        args=[str(doc_type_id), s3_key],
    )

    return SampleUploadResponse(doc_type_id=doc_type_id, s3_key=s3_key)


# ── Internal callback (called by AI worker) ────────────────────────────────────

class _SampleCallbackPayload(BaseModel):
    sample_markdown: Optional[str] = None
    sample_markdown_url: Optional[str] = None
    event_id: Optional[str] = None


@internal_router.patch("/{doc_type_id}", status_code=status.HTTP_200_OK)
async def worker_callback_doc_type(
    doc_type_id: uuid.UUID,
    payload: _SampleCallbackPayload,
    _key=Depends(verify_internal_api_key),
    session: AsyncSession = Depends(get_session),
):
    """AI worker callback: saves generated Markdown back to document_types."""
    sample_status = "READY" if (payload.sample_markdown or payload.sample_markdown_url) else "FAILED"
    await document_type_service.update_sample_markdown(
        doc_type_id=doc_type_id,
        sample_markdown=payload.sample_markdown,
        sample_markdown_url=payload.sample_markdown_url,
        sample_status=sample_status,
        session=session,
    )
    return {"status": sample_status, "event_id": payload.event_id}


# ── Public read endpoint (shared with Dev 1) ──────────────────────────────────

public_router = APIRouter(prefix="/document-types")


@public_router.get("/{doc_type_id}", response_model=DocumentTypeRead)
async def get_document_type_public(
    doc_type_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """
    Public read of a single document type by ID.
    Used by the student E-Form renderer to fetch form_schema.
    """
    return await document_type_service.get_public_document_type(doc_type_id, session)


@public_router.get("", response_model=PaginatedResponse[DocumentTypeRead])
async def list_document_types_public(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=100, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
):
    """
    Public read-only document type list.
    Used by Dev 1's student upload form (dropdown selection).
    """
    items, total = await document_type_service.list_public_document_types(session, page, size)
    return PaginatedResponse.build(
        items=[DocumentTypeRead.model_validate(d) for d in items],
        total=total,
        page=page,
        size=size,
    )


@public_router.get("/{doc_type_id}/sample/url")
async def get_sample_presigned_url_public(
    doc_type_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Public read of sample presigned URL."""
    doc_type = await document_type_service.get_public_document_type(doc_type_id, session)
    if not doc_type.sample_markdown_url:
        raise HTTPException(status_code=404, detail="Chưa có file mẫu")
    settings = get_settings()
    full_url = f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/{doc_type.sample_markdown_url}"
    storage = StorageService()
    presigned = await storage.generate_presigned_url(full_url, expires_in=600)
    return {"url": presigned}

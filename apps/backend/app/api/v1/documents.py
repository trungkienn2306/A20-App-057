"""
Documents API router — unified Dev 1 + Dev 2.

Endpoints:
  POST   /api/v1/documents/upload              — Student file upload (STUDENT only)
  POST   /api/v1/documents/e-form              — Student e-form submit (STUDENT only)
  GET    /api/v1/documents/e-form/schema/{id}  — E-Form schema for renderer
  GET    /api/v1/documents/my                  — Student: list own documents
  GET    /api/v1/documents/grouped             — Staff swimlane grouped by doc_type
  GET    /api/v1/documents/review-history      — Staff audit trail
  GET    /api/v1/documents/{id}                — Document detail (IDOR-protected)
  POST   /api/v1/documents/{id}/claim          — Staff claim (pessimistic lock)
  DELETE /api/v1/documents/{id}/claim          — Staff unclaim
  POST   /api/v1/documents/{id}/workflow-action — FSM state transition
"""

from __future__ import annotations

import io
import json
import logging
import uuid
from datetime import timedelta
from typing import Any, Dict, List, Optional, Tuple

from celery import Celery
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, UploadFile, status
from starlette.datastructures import UploadFile as StarletteUploadFile
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.config import get_settings
from app.core.datetime_utils import ensure_utc_aware, utc_now
from app.core.db import get_session
from app.core.security import (
    UserContext,
    get_current_user,
    require_role,
    require_staff,
    verify_internal_api_key,
)
from app.services.auth_guard import ValidationException, enforce_document_access

require_student = require_role("STUDENT")
DOCUMENT_TYPE_UNAVAILABLE_MESSAGE = "Loại đơn này hiện không khả dụng. Vui lòng chọn loại đơn khác."
WORKFLOW_NOT_CONFIGURED_MESSAGE = "Loại đơn này chưa được cấu hình luồng xử lý. Vui lòng chọn loại đơn khác."
from app.models.approval import Approval
from app.models.department import Department
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.enums import DocumentStatus, SubmissionType
from app.models.user import User
from app.schemas.document import (
    ClaimResponse,
    DocumentDetail,
    DocumentListResponse,
    DocumentUploadResponse,
    EFormSubmitResponse,
    GroupedDocumentList,
    StudentDocumentListItem,
    WorkflowActionRequest,
)
from app.services import claim_service, document_service, fsm_service
from app.services.document_type_service import get_form_schema
from app.services.form_validator_service import validate_form_data
from app.services.notification_service import (
    create_notification,
    create_submission_queue_notifications,
)

# ── Internal router (AI worker callbacks) ─────────────────────────────────────
internal_router = APIRouter(prefix="/internal/documents")
from app.services.storage_service import (
    FileTooLargeError,
    InvalidContentTypeError,
    MAX_FILE_SIZE_BYTES,
    StorageError,
    StorageService,
)
from app.integrations.depends import get_integration_service
from app.integrations.service import ExternalIntegrationService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents")

_CHUNK_SIZE: int = 8 * 1024  # 8 KiB
MAX_FORM_DATA_BYTES: int = 64 * 1024  # 64 KB — sufficient for any valid form payload


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _read_with_size_limit(
    file: UploadFile, max_bytes: int = MAX_FILE_SIZE_BYTES
) -> bytes:
    """Read UploadFile in chunks; raise HTTP 413 if size exceeds max_bytes."""
    buf = io.BytesIO()
    total = 0
    while True:
        chunk = await file.read(_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            )
        buf.write(chunk)
    return buf.getvalue()


async def _cleanup_uploaded_file(file_url: str) -> None:
    try:
        await StorageService().delete_file(file_url)
    except StorageError as exc:
        logger.warning("Failed to cleanup uploaded file %s: %s", file_url, exc)
    except Exception:
        logger.exception("Unexpected error while cleaning up uploaded file %s", file_url)


async def _cleanup_uploaded_files(file_urls: List[str]) -> None:
    for file_url in file_urls:
        try:
            await _cleanup_uploaded_file(file_url)
        except Exception:
            logger.exception(
                "Unexpected error while processing cleanup for uploaded file %s", file_url
            )


def _to_s3_key(file_url: str) -> str:
    settings = get_settings()
    prefix = f"{settings.s3_endpoint_url}/{settings.s3_bucket_name}/"
    return file_url[len(prefix):] if file_url.startswith(prefix) else file_url


async def _close_multipart_files(
    files: List[UploadFile | StarletteUploadFile],
) -> None:
    """Best-effort close for multipart file handles."""
    for file in files:
        try:
            await file.close()
        except Exception:
            pass


async def _get_student_sis_id(user_id: uuid.UUID, session: AsyncSession) -> str | None:
    """
    Fetch the string student_id (e.g. 'SV2021001') for the given user UUID.
    Returns None if the user has no student_id set.
    """
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    return user.student_id if user else None


async def _enrich_document_external_context(
    doc: Document,
    user_id: uuid.UUID,
    session: AsyncSession,
    integration: ExternalIntegrationService,
) -> None:
    try:
        sis_student_id = await _get_student_sis_id(user_id, session)
        if sis_student_id:
            doc.external_context = await integration.enrich_student_context(sis_student_id)
    except Exception as exc:
        logger.warning("SIS enrichment failed for user %s: %s", user_id, exc)
        doc.external_context = {"sis_error": "Student context unavailable"}


def _parse_form_data_json(form_data: str) -> Dict[str, Any]:
    if len(form_data.encode("utf-8")) > MAX_FORM_DATA_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"form_data exceeds the {MAX_FORM_DATA_BYTES // 1024} KB limit.",
        )

    try:
        raw_form_data = json.loads(form_data)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="form_data must be valid JSON.",
        ) from exc

    if not isinstance(raw_form_data, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="form_data must be a JSON object.",
        )

    return raw_form_data


def _extract_file_upload_field_ids(form_schema: Optional[Dict[str, Any]]) -> List[str]:
    schema_obj = form_schema
    if schema_obj is not None and hasattr(schema_obj, "model_dump"):
        schema_obj = schema_obj.model_dump()
    if not isinstance(schema_obj, dict):
        return []

    fields = schema_obj.get("fields")
    if not isinstance(fields, list):
        return []

    file_field_ids: List[str] = []
    for field in fields:
        if not isinstance(field, dict):
            continue
        raw_type = field.get("type")
        if not isinstance(raw_type, str) or raw_type.upper() != "FILE_UPLOAD":
            continue
        field_id = field.get("id") or field.get("name")
        if isinstance(field_id, str) and field_id:
            file_field_ids.append(field_id)

    return file_field_ids


def _extract_file_upload_field_configs(
    form_schema: Optional[Dict[str, Any]],
) -> List[Tuple[str, bool]]:
    """Return (field_id, allow_multiple) for FILE_UPLOAD fields."""
    schema_obj = form_schema
    if schema_obj is not None and hasattr(schema_obj, "model_dump"):
        schema_obj = schema_obj.model_dump()
    if not isinstance(schema_obj, dict):
        return []

    fields = schema_obj.get("fields")
    if not isinstance(fields, list):
        return []

    configs: List[Tuple[str, bool]] = []
    for field in fields:
        if not isinstance(field, dict):
            continue
        raw_type = field.get("type")
        if not isinstance(raw_type, str) or raw_type.upper() != "FILE_UPLOAD":
            continue
        field_id = field.get("id") or field.get("name")
        if not isinstance(field_id, str) or not field_id:
            continue
        allow_multiple = bool(field.get("allow_multiple", False))
        configs.append((field_id, allow_multiple))

    return configs


def _build_student_list_item(
    doc: Document,
    doc_type_name: str,
    current_dept_name: Optional[str],
) -> StudentDocumentListItem:
    return StudentDocumentListItem(
        id=doc.id,
        doc_type_id=doc.doc_type_id,
        document_type_name=doc_type_name,
        file_name=doc.file_name or "",
        status=doc.status,
        current_dept_name=current_dept_name,
        created_at=ensure_utc_aware(doc.created_at),
        updated_at=ensure_utc_aware(doc.updated_at),
    )


async def _resolve_doc_type(
    doc_type_id: uuid.UUID, session: AsyncSession
) -> Optional[DocumentType]:
    return await session.get(DocumentType, doc_type_id)


# ── Student: Upload ───────────────────────────────────────────────────────────

@router.post(
    "/upload",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=DocumentUploadResponse,
    summary="Upload a document for processing",
    tags=["Documents — Student"],
)
async def upload_document(
    file: UploadFile,
    doc_type_id: uuid.UUID = Form(...),
    form_data: Optional[str] = Form(default=None),
    current_user: UserContext = Depends(require_student),
    session: AsyncSession = Depends(get_session),
    integration: ExternalIntegrationService = Depends(get_integration_service),
) -> DocumentUploadResponse:
    """Upload a file, create a pending document record, and enqueue AI work.

    If `form_data` is provided, this endpoint supports FULL submission mode
    (file + dynamic form payload) and validates form data against form_schema.
    """

    # Validate doc_type_id exists
    doc_type = await _resolve_doc_type(doc_type_id, session)
    if not doc_type:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document type not found.",
        )

    if not doc_type.is_active:
        raise ValidationException(
            error_code="VALIDATION_DOCUMENT_TYPE_UNAVAILABLE",
            message=DOCUMENT_TYPE_UNAVAILABLE_MESSAGE,
        )

    # Validate allow_scan flag
    if not getattr(doc_type, "allow_scan", True):
        raise ValidationException(
            error_code="VALIDATION_SCAN_NOT_ALLOWED",
            message=f"Loại đơn '{doc_type.name}' không hỗ trợ nộp hồ sơ dạng scan.",
        )
    if not doc_type.workflow_steps:
        raise ValidationException(
            error_code="VALIDATION_WORKFLOW_NOT_CONFIGURED",
            message=WORKFLOW_NOT_CONFIGURED_MESSAGE,
        )

    parsed_form_data: Optional[dict] = None
    if form_data:
        if len(form_data.encode("utf-8")) > MAX_FORM_DATA_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"form_data exceeds the {MAX_FORM_DATA_BYTES // 1024} KB limit.",
            )
        try:
            raw_form_data = json.loads(form_data)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="form_data must be valid JSON.",
            ) from exc
        if not isinstance(raw_form_data, dict):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="form_data must be a JSON object.",
            )
        parsed_form_data = raw_form_data
        validate_form_data(parsed_form_data, getattr(doc_type, "form_schema", None))

    file_content = await _read_with_size_limit(file)
    filename = file.filename or "upload"
    content_type = file.content_type or "application/octet-stream"
    storage_service = StorageService()

    try:
        file_url = await storage_service.upload_file(
            file_content=file_content,
            filename=filename,
            content_type=content_type,
            student_id=current_user.id,
        )
    except InvalidContentTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except StorageError as exc:
        logger.error("Storage upload failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="File upload failed. Please try again later.",
        ) from exc

    # Resolve workflow context from document type
    sla_deadline = utc_now() + timedelta(hours=doc_type.sla_hours)
    first_dept_id: Optional[uuid.UUID] = None
    doc_type_name = doc_type.name

    # Set current_dept_id to the first workflow step's dept
    if doc_type.workflow_steps:
        first_step = doc_type.workflow_steps[0]
        dept_id_str = first_step.get("dept_id")
        if dept_id_str:
            try:
                first_dept_id = uuid.UUID(dept_id_str)
            except (ValueError, AttributeError):
                pass

    now = utc_now()
    submission_type = (
        SubmissionType.FULL if parsed_form_data is not None else SubmissionType.SCAN
    )

    doc = Document(
        student_id=current_user.id,
        doc_type_id=doc_type_id,
        file_name=filename,
        file_url=file_url,
        file_size=len(file_content),
        content_type=content_type,
        submission_type=submission_type,
        status=DocumentStatus.PENDING_AI,
        current_dept_id=first_dept_id,
        sla_deadline=sla_deadline,
        form_data=parsed_form_data,
        created_at=now,
        updated_at=now,
    )

    try:
        session.add(doc)
        await session.flush()
        await session.refresh(doc)

        await _enrich_document_external_context(doc, current_user.id, session, integration)

        sample_file_s3_key = getattr(doc_type, "sample_markdown_url", None)
        if sample_file_s3_key:
            celery_app = Celery(broker=get_settings().redis_url)
            celery_app.send_task(
                "ai_worker.verify_document",
                args=[str(doc.id), _to_s3_key(file_url), sample_file_s3_key],
            )
        else:
            doc.status = DocumentStatus.PENDING_REVIEW_MANUAL
            doc.updated_at = utc_now()

        await create_notification(
            session=session,
            user_id=current_user.id,
            document_id=doc.id,
            status="SUBMITTED",
        )
        await create_submission_queue_notifications(
            session=session,
            document_id=doc.id,
            target_dept_id=first_dept_id,
            doc_type_name=doc_type_name,
        )
        await session.commit()
    except HTTPException:
        await session.rollback()
        await _cleanup_uploaded_file(file_url)
        raise
    except Exception as exc:
        await session.rollback()
        await _cleanup_uploaded_file(file_url)
        logger.warning("Failed to dispatch AI job for document_id=%s: %s", doc.id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document upload failed. Please try again later.",
        ) from exc

    return DocumentUploadResponse(
        document_id=doc.id,
        status=doc.status,
        file_url=file_url,
    )


# ── Student: E-Form Submit (multipart, supports FILE_UPLOAD) ──────────────────

@router.post(
    "/e-form",
    status_code=status.HTTP_201_CREATED,
    response_model=EFormSubmitResponse,
    summary="Submit an e-form with optional file fields",
    tags=["Documents — Student"],
)
async def submit_e_form(
    request: Request,
    doc_type_id: uuid.UUID = Form(...),
    form_data: str = Form(...),
    current_user: UserContext = Depends(require_student),
    session: AsyncSession = Depends(get_session),
    integration: ExternalIntegrationService = Depends(get_integration_service),
) -> EFormSubmitResponse:
    """
    Submit an e-form via multipart/form-data.

    FILE_UPLOAD fields are uploaded to storage and normalized into URL strings
    in form_data before schema validation and persistence.
    """
    doc_type = await _resolve_doc_type(doc_type_id, session)
    if not doc_type:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document type not found",
        )

    if not doc_type.is_active:
        raise ValidationException(
            error_code="VALIDATION_DOCUMENT_TYPE_UNAVAILABLE",
            message=DOCUMENT_TYPE_UNAVAILABLE_MESSAGE,
        )

    # Validate allow_eform flag
    if not getattr(doc_type, "allow_eform", True):
        raise ValidationException(
            error_code="VALIDATION_EFORM_NOT_ALLOWED",
            message=f"Loại đơn '{doc_type.name}' không hỗ trợ nộp qua biểu mẫu điện tử.",
        )
    if not doc_type.workflow_steps:
        raise ValidationException(
            error_code="VALIDATION_WORKFLOW_NOT_CONFIGURED",
            message=WORKFLOW_NOT_CONFIGURED_MESSAGE,
        )

    parsed_form_data = _parse_form_data_json(form_data)
    form_schema = getattr(doc_type, "form_schema", None)
    file_field_configs = _extract_file_upload_field_configs(form_schema)
    for field_id, _ in file_field_configs:
        parsed_form_data.pop(field_id, None)
    uploaded_file_urls: List[str] = []
    multipart = None

    try:
        multipart = await request.form()
        storage_service = StorageService()

        for field_id, allow_multiple in file_field_configs:
            upload_key = f"file__{field_id}"
            uploaded_files = [
                file
                for file in multipart.getlist(upload_key)
                if isinstance(file, (UploadFile, StarletteUploadFile)) and file.filename
            ]
            if not uploaded_files:
                continue

            if not allow_multiple and len(uploaded_files) > 1:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Field '{field_id}' only accepts one file.",
                )

            field_file_urls: List[str] = []
            try:
                for uploaded_file in uploaded_files:
                    file_content = await _read_with_size_limit(uploaded_file)
                    filename = uploaded_file.filename or f"{field_id}-upload"
                    content_type = uploaded_file.content_type or "application/octet-stream"

                    try:
                        file_url = await storage_service.upload_file(
                            file_content=file_content,
                            filename=filename,
                            content_type=content_type,
                            student_id=current_user.id,
                        )
                    except InvalidContentTypeError as exc:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=str(exc),
                        ) from exc
                    except FileTooLargeError as exc:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=str(exc),
                        ) from exc
                    except StorageError as exc:
                        logger.error("Storage upload failed for e-form field %s: %s", field_id, exc)
                        raise HTTPException(
                            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="File upload failed. Please try again later.",
                        ) from exc

                    field_file_urls.append(file_url)
                    uploaded_file_urls.append(file_url)
            finally:
                await _close_multipart_files(uploaded_files)

            if allow_multiple:
                parsed_form_data[field_id] = field_file_urls
            elif field_file_urls:
                parsed_form_data[field_id] = field_file_urls[0]

        validate_form_data(parsed_form_data, form_schema)
    except Exception:
        await _cleanup_uploaded_files(uploaded_file_urls)
        raise
    finally:
        if multipart is not None:
            for _, form_value in multipart.multi_items():
                if not isinstance(form_value, (UploadFile, StarletteUploadFile)):
                    continue
                try:
                    await form_value.close()
                except Exception as close_exc:
                    logger.warning("Failed to close multipart upload file: %s", close_exc)

    sla_deadline = utc_now() + timedelta(hours=doc_type.sla_hours)

    # Auto-route to ROUTED_STEP_0 with first dept (Ground Truth: EFORM skips AI)
    first_dept_id: Optional[uuid.UUID] = None
    if doc_type.workflow_steps:
        first_step = doc_type.workflow_steps[0]
        dept_id_str = first_step.get("dept_id")
        if dept_id_str:
            try:
                first_dept_id = uuid.UUID(dept_id_str)
            except (ValueError, AttributeError):
                pass

    now = utc_now()
    doc = Document(
        student_id=current_user.id,
        doc_type_id=doc_type_id,
        file_name=None,          # No file for e-form
        file_url=None,           # Nullable for EFORM per Ground Truth
        submission_type=SubmissionType.EFORM,
        status=DocumentStatus.ROUTED_STEP_0,  # Skip PENDING_AI, go directly to step 0
        current_step_index=0,
        current_dept_id=first_dept_id,
        sla_deadline=sla_deadline,
        form_data=parsed_form_data,  # Store in form_data, NOT extracted_data
        created_at=now,
        updated_at=now,
    )

    try:
        session.add(doc)
        await session.flush()
        await session.refresh(doc)

        await _enrich_document_external_context(doc, current_user.id, session, integration)

        await create_notification(
            session=session,
            user_id=current_user.id,
            document_id=doc.id,
            status="SUBMITTED",
        )
        await create_submission_queue_notifications(
            session=session,
            document_id=doc.id,
            target_dept_id=first_dept_id,
            doc_type_name=doc_type.name,
        )
        await session.commit()
    except Exception as exc:
        await session.rollback()
        await _cleanup_uploaded_files(uploaded_file_urls)
        logger.exception("Failed to persist e-form submission: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="E-form submission failed. Please try again later.",
        ) from exc

    return EFormSubmitResponse(
        document_id=doc.id,
        status=DocumentStatus.ROUTED_STEP_0,
        message="Đơn đã được tiếp nhận và chuyển đến bộ phận xử lý.",
    )


# ── Student: E-Form schema (renderer feed) ───────────────────────────────────

@router.get(
    "/e-form/schema/{doc_type_id}",
    summary="Get E-Form schema for the dynamic form renderer",
    tags=["Documents — Student"],
)
async def get_eform_schema(
    doc_type_id: uuid.UUID,
    current_user: UserContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """
    Return the form_schema for a document type.
    Used by the frontend E-Form renderer to build the dynamic form.
    Raises 404 if doc_type not found, 422 if E-Form not allowed.
    """
    return await get_form_schema(doc_type_id, session)


# ── Student: List my documents ────────────────────────────────────────────────

@router.get(
    "/my",
    response_model=DocumentListResponse,
    summary="List my submitted documents (student)",
    tags=["Documents — Student"],
)
async def list_my_documents(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    current_user: UserContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> DocumentListResponse:
    """Return paginated documents owned by the authenticated student."""

    filters = Document.student_id == current_user.id
    total_query = select(func.count()).select_from(Document).where(filters)
    total = (await session.execute(total_query)).scalar_one()

    offset = (page - 1) * size
    docs_query = (
        select(
            Document,
            DocumentType.name.label("doc_type_name"),
            Department.name.label("current_dept_name"),
        )
        .join(DocumentType, Document.doc_type_id == DocumentType.id, isouter=True)
        .join(Department, Document.current_dept_id == Department.id, isouter=True)
        .where(filters)
        .order_by(Document.created_at.desc())
        .offset(offset)
        .limit(size)
    )
    rows = (await session.execute(docs_query)).all()

    return DocumentListResponse(
        items=[
            _build_student_list_item(
                row[0],
                row[1] or "Hồ sơ sinh viên",
                row[2],
            )
            for row in rows
        ],
        total=total,
        page=page,
        size=size,
    )


# ── Staff: Grouped swimlane ───────────────────────────────────────────────────

@router.get(
    "/grouped",
    response_model=List[GroupedDocumentList],
    summary="Staff swimlane — documents grouped by doc_type",
    tags=["Documents — Staff"],
)
async def list_documents_grouped(
    status_filter: Optional[DocumentStatus] = Query(default=None, alias="status"),
    doc_type_id: Optional[uuid.UUID] = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    current_user: UserContext = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
):
    """
    Returns documents grouped by doc_type for the staff swimlane dashboard.
    Ordered by sla_deadline ASC for SLA prioritisation.
    """
    dept_id = current_user.dept_id
    if not dept_id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff account is not assigned to a department.",
        )
    return await document_service.list_documents_for_staff(
        dept_id=dept_id,
        actor_role=current_user.role,
        session=session,
        status_filter=status_filter,
        doc_type_id_filter=doc_type_id,
        page=page,
        size=size,
    )


# ── Review History ─────────────────────────────────────────────────────────────
# MUST be before /{document_id} to avoid being swallowed by the UUID path param.

@router.get(
    "/review-history",
    summary="Staff audit trail — approvals performed by the current user",
    tags=["Documents — Staff"],
)
async def get_review_history(
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    current_user: UserContext = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
):
    """
    Return all Approval records where actor_id == current_user.id,
    ordered by created_at DESC. Includes document id, action, comment.
    """
    offset = (page - 1) * size

    count_q = select(func.count()).select_from(Approval).where(
        Approval.actor_id == current_user.id
    )
    total = (await session.execute(count_q)).scalar_one()

    rows_q = (
        select(Approval)
        .where(Approval.actor_id == current_user.id)
        .order_by(Approval.created_at.desc())
        .offset(offset)
        .limit(size)
    )
    approvals = (await session.execute(rows_q)).scalars().all()

    items = [
        {
            "id": str(a.id),
            "document_id": str(a.document_id),
            "actor_id": str(a.actor_id),
            "action": a.action.value if hasattr(a.action, "value") else a.action,
            "comment": a.comment,
            "created_at": ensure_utc_aware(a.created_at).isoformat() if a.created_at else None,
        }
        for a in approvals
    ]

    return {"items": items, "total": total, "page": page, "size": size}


# ── Document Detail ───────────────────────────────────────────────────────────

@router.get(
    "/{document_id}",
    response_model=DocumentDetail,
    summary="Get document detail",
    tags=["Documents"],
)
async def get_document(
    document_id: uuid.UUID,
    current_user: UserContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """
    Get full document detail including AI analysis and routing history.
    STUDENT: IDOR-protected — can only view their own document (SRS SYS-AUTH-02).
    file_url is replaced with a 1-hour presigned URL so the browser can fetch
    directly from MinIO without exposing internal credentials.
    """
    detail = await document_service.get_document_detail(
        document_id=document_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        actor_dept_id=current_user.dept_id,
        session=session,
    )

    storage = StorageService()

    if detail.file_url:
        try:
            detail.file_url = await storage.generate_presigned_url(
                detail.file_url, expires_in=3600
            )
        except Exception:
            logger.warning(
                "Could not generate presigned URL for document %s", document_id
            )

    # Presign any FILE_UPLOAD values stored inside form_data
    if detail.form_data:
        file_field_ids = _extract_file_upload_field_ids(detail.form_schema)
        presigned_form_data = dict(detail.form_data)
        for field_id in file_field_ids:
            raw_url = presigned_form_data.get(field_id)
            if isinstance(raw_url, str) and raw_url.startswith("http"):
                try:
                    presigned_form_data[field_id] = await storage.generate_presigned_url(
                        raw_url, expires_in=3600
                    )
                except Exception:
                    logger.warning(
                        "Could not presign form_data[%s] for document %s",
                        field_id,
                        document_id,
                    )
            elif isinstance(raw_url, list):
                presigned_values: List[str] = []
                for item in raw_url:
                    if not isinstance(item, str) or not item.startswith("http"):
                        continue
                    try:
                        presigned_values.append(
                            await storage.generate_presigned_url(item, expires_in=3600)
                        )
                    except Exception:
                        logger.warning(
                            "Could not presign form_data[%s] item for document %s",
                            field_id,
                            document_id,
                        )
                        presigned_values.append(item)
                presigned_form_data[field_id] = presigned_values
        detail.form_data = presigned_form_data

    return detail


# ── Pessimistic Lock — Claim ──────────────────────────────────────────────────

@router.post(
    "/{document_id}/claim",
    response_model=ClaimResponse,
    summary="Staff claim document (pessimistic lock)",
    tags=["Documents — Staff"],
)
async def claim_document(
    document_id: uuid.UUID,
    current_user: UserContext = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
):
    """
    Staff claims a document for processing (pessimistic lock).

    - Uses SELECT FOR UPDATE row-level lock
    - Returns HTTP 409 RESOURCE_ALREADY_CLAIMED if already taken
    - Returns HTTP 403 if document is not in staff's department
    """
    doc = await claim_service.claim_document(
        document_id=document_id,
        staff_id=current_user.id,
        staff_dept_id=current_user.dept_id,
        session=session,
    )
    return ClaimResponse(
        id=doc.id,
        status=doc.status,
        locked_by_id=doc.locked_by_id,
        locked_at=ensure_utc_aware(doc.locked_at),
        message="Đã tiếp nhận hồ sơ thành công.",
    )


# ── Pessimistic Lock — Unclaim ────────────────────────────────────────────────

@router.delete(
    "/{document_id}/claim",
    response_model=ClaimResponse,
    summary="Staff unclaim document",
    tags=["Documents — Staff"],
)
async def unclaim_document(
    document_id: uuid.UUID,
    current_user: UserContext = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
):
    """
    Staff releases a claimed document back to the queue.
    Only the current lock holder can unclaim — returns 403 otherwise.
    """
    doc = await claim_service.unclaim_document(
        document_id=document_id,
        staff_id=current_user.id,
        session=session,
    )
    return ClaimResponse(
        id=doc.id,
        status=doc.status,
        locked_by_id=None,
        locked_at=None,
        message="Đã hoàn trả hồ sơ về hàng đợi.",
    )


# ── FSM Workflow Action ───────────────────────────────────────────────────────

@router.post(
    "/{document_id}/workflow-action",
    response_model=DocumentDetail,
    summary="Execute workflow action (FSM state transition)",
    tags=["Documents — Staff"],
)
async def execute_workflow_action(
    document_id: uuid.UUID,
    payload: WorkflowActionRequest,
    current_user: UserContext = Depends(require_staff),
    session: AsyncSession = Depends(get_session),
):
    """
    Execute a workflow action on a document (FSM state transition).

    Actions:
    - APPROVE: advance to next step, or APPROVED_FINAL if at last step
    - REJECT: mark as REJECTED (comment mandatory)
    - REQUEST_REVISION: send back to student as NEEDS_UPDATE (comment mandatory)
    - VERIFIED: same advance logic as APPROVE (alias for step verification)

    Writes an Approval audit trail row for every action.
    """
    doc = await session.get(Document, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    enforce_document_access(
        user=current_user,
        document_owner_id=doc.student_id,
        current_step_dept_id=doc.current_dept_id,
        context="workflow action",
    )
    doc = await fsm_service.process_workflow_action(
        document_id=document_id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        actor_dept_id=current_user.dept_id,
        payload=payload,
        session=session,
    )
    return await document_service.get_document_detail(
        document_id=doc.id,
        actor_id=current_user.id,
        actor_role=current_user.role,
        actor_dept_id=current_user.dept_id,
        session=session,
    )


# ── Internal: AI worker callback ──────────────────────────────────────────────

from pydantic import BaseModel as _BaseModel, model_validator as _model_validator


class _AICallbackPayload(_BaseModel):
    """Payload AI worker gửi về sau khi xử lý xong."""
    ai_result: Optional[str] = None
    ai_error: Optional[str] = None
    accepted: Optional[bool] = None
    event_id: Optional[str] = None

    @_model_validator(mode="after")
    def validate_outcome(self) -> "_AICallbackPayload":
        has_result = self.ai_result is not None
        has_error = self.ai_error is not None
        if has_result == has_error:
            raise ValueError("Provide exactly one of ai_result or ai_error")
        if has_result and self.accepted is None:
            raise ValueError("accepted is required when ai_result is provided")
        return self


@internal_router.patch("/{document_id}", status_code=status.HTTP_200_OK)
async def ai_worker_callback(
    document_id: uuid.UUID,
    payload: _AICallbackPayload,
    _key=Depends(verify_internal_api_key),
    session: AsyncSession = Depends(get_session),
):
    """
    AI worker callback: cập nhật kết quả xử lý AI và route đơn sang staff.

    - Nếu có ai_result → ROUTED_STEP_0 (chuyển sang staff xử lý)
    - Nếu có ai_error  → ROUTED_STEP_0 với lỗi AI để staff xử lý thủ công
    """
    query = select(Document).where(Document.id == document_id).with_for_update()
    result = (await session.execute(query)).scalar_one_or_none()
    if not result:
        raise HTTPException(status_code=404, detail="Document not found")

    if result.status != DocumentStatus.PENDING_AI:
        logger.info(
            "Ignoring duplicate AI callback for doc %s with status=%s",
            document_id,
            result.status,
        )
        extracted_data = result.extracted_data if isinstance(result.extracted_data, dict) else {}
        return {
            "status": result.status.value,
            "document_id": str(document_id),
            "accepted": extracted_data.get("accepted"),
            "event_id": extracted_data.get("event_id"),
            "idempotent": True,
        }

    now = utc_now()

    if payload.ai_error:
        result.ocr_raw_text = f"AI_ERROR: {payload.ai_error}"
        result.extracted_data = {
            "accepted": False,
            "ai_error": payload.ai_error,
            "event_id": payload.event_id,
        }
        logger.warning("AI processing error for doc %s: %s", document_id, payload.ai_error)
    else:
        result.ocr_raw_text = payload.ai_result
        result.extracted_data = {
            "accepted": payload.accepted,
            "ai_result": payload.ai_result,
            "event_id": payload.event_id,
        }
        logger.info(
            "AI processing done for doc %s, accepted=%s, routed to ROUTED_STEP_0",
            document_id, payload.accepted,
        )

    result.status = DocumentStatus.ROUTED_STEP_0
    result.updated_at = now
    await session.commit()
    return {
        "status": result.status.value,
        "document_id": str(document_id),
        "accepted": payload.accepted if not payload.ai_error else False,
        "event_id": payload.event_id,
    }

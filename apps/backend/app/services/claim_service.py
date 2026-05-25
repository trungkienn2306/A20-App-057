"""
Claim service — pessimistic DB lock for document concurrency control.

Uses SELECT FOR UPDATE to acquire a row-level lock, preventing two staff
members from claiming the same document simultaneously.

SRS reference: T2.2 — Cơ chế Khóa Tranh Chấp (Pessimistic DB Lock)
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.core.datetime_utils import utc_now
from app.core.logging_config import get_logger
from app.exceptions.domain import (
    ForbiddenException,
    NotFoundException,
    NotLockHolderException,
    ResourceAlreadyClaimedException,
)
from app.models.document import Document
from app.models.enums import DocumentStatus

logger = get_logger(__name__)


async def claim_document(
    document_id: uuid.UUID,
    staff_id: uuid.UUID,
    staff_dept_id: uuid.UUID | None,
    session: AsyncSession,
) -> Document:
    """
    Atomically claim a document for processing.

    Steps:
    1. SELECT ... FOR UPDATE — acquires row-level lock (blocks concurrent claims)
    2. Verify document exists → 404 if not
    3. Verify staff's dept matches document's current_dept_id → 403 if mismatch
    4. Check locked_by_id:
       - NOT NULL → HTTP 409 RESOURCE_ALREADY_CLAIMED
       - NULL → set locked_by_id + locked_at, commit
    """
    # SELECT FOR UPDATE ensures only one transaction proceeds at a time
    stmt = (
        select(Document)
        .where(Document.id == document_id)
        .with_for_update()
    )
    result = await session.execute(stmt)
    doc = result.scalar_one_or_none()

    if not doc:
        raise NotFoundException("Đơn")

    # Staff can only claim documents in their own department
    if staff_dept_id and doc.current_dept_id != staff_dept_id:
        raise ForbiddenException("Đơn này không thuộc thẩm quyền xử lý của phòng ban bạn.")

    if doc.locked_by_id is not None:
        # Document already claimed — respond with 409 per SRS T2.2
        logger.warning(
            "Claim conflict: document=%s already locked by=%s, attempted by=%s",
            document_id,
            doc.locked_by_id,
            staff_id,
        )
        raise ResourceAlreadyClaimedException()

    doc.locked_by_id = staff_id
    doc.locked_at = utc_now()
    doc.updated_at = utc_now()
    session.add(doc)
    await session.commit()
    await session.refresh(doc)

    logger.info("Document %s claimed by staff %s", document_id, staff_id)
    return doc


async def unclaim_document(
    document_id: uuid.UUID,
    staff_id: uuid.UUID,
    session: AsyncSession,
) -> Document:
    """
    Release a claimed document back to the queue.

    Only the current lock holder can unclaim.
    Returns 403 NOT_LOCK_HOLDER if another user attempts it.
    """
    stmt = (
        select(Document)
        .where(Document.id == document_id)
        .with_for_update()
    )
    result = await session.execute(stmt)
    doc = result.scalar_one_or_none()

    if not doc:
        raise NotFoundException("Đơn")

    if doc.locked_by_id != staff_id:
        raise NotLockHolderException()

    doc.locked_by_id = None
    doc.locked_at = None
    doc.updated_at = utc_now()
    session.add(doc)
    await session.commit()
    await session.refresh(doc)

    logger.info("Document %s unclaimed by staff %s", document_id, staff_id)
    return doc

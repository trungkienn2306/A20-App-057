"""
Unit tests for claim_service — pessimistic lock concurrency control.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    create_department,
    create_document,
    create_document_type,
)
from app.exceptions.domain import (
    ForbiddenException,
    NotLockHolderException,
    ResourceAlreadyClaimedException,
)
from app.services.claim_service import claim_document, unclaim_document


class TestClaimDocument:
    @pytest.mark.asyncio
    async def test_claim_sets_lock(self, session: AsyncSession):
        dept = await create_department(session, code="CLM_A")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)
        staff_id = uuid.uuid4()

        result = await claim_document(doc.id, staff_id, dept.id, session)

        assert result.locked_by_id == staff_id
        assert result.locked_at is not None

    @pytest.mark.asyncio
    async def test_double_claim_raises_409(self, session: AsyncSession):
        dept = await create_department(session, code="CLM_DBL")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        staff1_id = uuid.uuid4()
        staff2_id = uuid.uuid4()

        await claim_document(doc.id, staff1_id, dept.id, session)

        with pytest.raises(ResourceAlreadyClaimedException):
            await claim_document(doc.id, staff2_id, dept.id, session)

    @pytest.mark.asyncio
    async def test_wrong_dept_claim_raises_403(self, session: AsyncSession):
        dept = await create_department(session, code="CLM_DEPT")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        wrong_dept_id = uuid.uuid4()
        with pytest.raises(ForbiddenException):
            await claim_document(doc.id, uuid.uuid4(), wrong_dept_id, session)

    @pytest.mark.asyncio
    async def test_admin_can_claim_any_dept(self, session: AsyncSession):
        """Admin has dept_id=None — skip dept check."""
        dept = await create_department(session, code="CLM_ADM")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        admin_id = uuid.uuid4()
        # dept_id=None simulates ADMIN role
        result = await claim_document(doc.id, admin_id, None, session)
        assert result.locked_by_id == admin_id


class TestUnclaimDocument:
    @pytest.mark.asyncio
    async def test_lock_holder_can_unclaim(self, session: AsyncSession):
        dept = await create_department(session, code="UNCLM_A")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)
        staff_id = uuid.uuid4()

        await claim_document(doc.id, staff_id, dept.id, session)
        result = await unclaim_document(doc.id, staff_id, session)

        assert result.locked_by_id is None
        assert result.locked_at is None

    @pytest.mark.asyncio
    async def test_non_holder_unclaim_raises_403(self, session: AsyncSession):
        dept = await create_department(session, code="UNCLM_B")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)
        staff_id = uuid.uuid4()

        await claim_document(doc.id, staff_id, dept.id, session)

        other_staff_id = uuid.uuid4()
        with pytest.raises(NotLockHolderException):
            await unclaim_document(doc.id, other_staff_id, session)

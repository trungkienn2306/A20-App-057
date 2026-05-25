"""
Unit tests for document_service — SLA logic and grouping.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    create_department,
    create_document,
    create_document_type,
)
from app.models.enums import DocumentStatus
from app.services.document_service import _to_list_item


class TestSlaCalculation:
    """Tests for is_overdue and is_near_deadline flags (the bug we fixed)."""

    def _make_doc_stub(
        self,
        dept_id: uuid.UUID,
        doc_type_id: uuid.UUID,
        sla_deadline: datetime,
    ):
        """Return a minimal Document-like object for _to_list_item tests."""

        class DocStub:
            id = uuid.uuid4()
            student_id = uuid.uuid4()
            locked_by_id = None
            ai_confidence = None
            status = DocumentStatus.ROUTED_STEP_0
            current_step_index = 0
            created_at = datetime.now(tz=timezone.utc)

        stub = DocStub()
        stub.doc_type_id = doc_type_id
        stub.sla_deadline = sla_deadline
        return stub

    def test_overdue_doc_is_not_near_deadline(self):
        """Overdue docs must NOT be marked as near_deadline simultaneously."""
        dept_id = uuid.uuid4()
        dt_id = uuid.uuid4()
        past = datetime.now(tz=timezone.utc) - timedelta(hours=2)
        stub = self._make_doc_stub(dept_id, dt_id, past)
        item = _to_list_item(stub, {dt_id: "Test"})

        assert item.is_overdue is True
        assert item.is_near_deadline is False  # was a bug — now fixed

    def test_near_deadline_doc_flagged_correctly(self):
        """Doc due in 1 hour → is_near_deadline True, is_overdue False."""
        dept_id = uuid.uuid4()
        dt_id = uuid.uuid4()
        near = datetime.now(tz=timezone.utc) + timedelta(hours=1)
        stub = self._make_doc_stub(dept_id, dt_id, near)
        item = _to_list_item(stub, {dt_id: "Test"})

        assert item.is_overdue is False
        assert item.is_near_deadline is True

    def test_healthy_doc_no_flags(self):
        """Doc due in 10 hours → neither flag set."""
        dept_id = uuid.uuid4()
        dt_id = uuid.uuid4()
        safe = datetime.now(tz=timezone.utc) + timedelta(hours=10)
        stub = self._make_doc_stub(dept_id, dt_id, safe)
        item = _to_list_item(stub, {dt_id: "Test"})

        assert item.is_overdue is False
        assert item.is_near_deadline is False


class TestListDocumentsForStaff:
    @pytest.mark.asyncio
    async def test_returns_only_dept_documents(self, session: AsyncSession):
        from app.services.document_service import list_documents_for_staff

        dept = await create_department(session, code="DEPT_A")
        other_dept = await create_department(session, name="Other", code="DEPT_B")
        dt = await create_document_type(session, dept.id)

        student_id = uuid.uuid4()
        await create_document(session, student_id, dt.id, dept.id)
        await create_document(session, student_id, dt.id, other_dept.id)  # should NOT appear

        groups = await list_documents_for_staff(dept.id, "STAFF", session)
        total = sum(g.total for g in groups)
        assert total == 1

    @pytest.mark.asyncio
    async def test_groups_by_doc_type(self, session: AsyncSession):
        from app.services.document_service import list_documents_for_staff

        dept = await create_department(session, code="DEPT_GRP")
        dt1 = await create_document_type(session, dept.id, name="Type A")
        dt2 = await create_document_type(session, dept.id, name="Type B")

        student_id = uuid.uuid4()
        await create_document(session, student_id, dt1.id, dept.id)
        await create_document(session, student_id, dt1.id, dept.id)
        await create_document(session, student_id, dt2.id, dept.id)

        groups = await list_documents_for_staff(dept.id, "STAFF", session)
        assert len(groups) == 2
        totals = {g.doc_type_name: g.total for g in groups}
        assert totals["Type A"] == 2
        assert totals["Type B"] == 1

    @pytest.mark.asyncio
    async def test_empty_queue_returns_empty_list(self, session: AsyncSession):
        from app.services.document_service import list_documents_for_staff

        dept = await create_department(session, code="EMPTY_DEPT")
        groups = await list_documents_for_staff(dept.id, "STAFF", session)
        assert groups == []

    @pytest.mark.asyncio
    async def test_returns_submitted_department_documents_for_staff_and_approver(self, session: AsyncSession):
        from app.services.document_service import list_documents_for_staff

        dept = await create_department(session, code="SHARED_QUEUE")
        dt = await create_document_type(session, dept.id, name="Shared Queue Type")
        await create_document(session, uuid.uuid4(), dt.id, dept.id)

        staff_groups = await list_documents_for_staff(dept.id, "STAFF", session)
        approver_groups = await list_documents_for_staff(dept.id, "APPROVER", session)

        assert sum(g.total for g in staff_groups) == 1
        assert sum(g.total for g in approver_groups) == 1

    @pytest.mark.asyncio
    async def test_admin_returns_submitted_documents_across_departments(self, session: AsyncSession):
        from app.services.document_service import list_documents_for_staff

        dept = await create_department(session, code="ADMIN_Q_A")
        other_dept = await create_department(session, name="Admin Queue B", code="ADMIN_Q_B")
        dt = await create_document_type(session, dept.id, name="Admin Queue Type")
        await create_document(session, uuid.uuid4(), dt.id, dept.id)
        await create_document(session, uuid.uuid4(), dt.id, other_dept.id)

        groups = await list_documents_for_staff(None, "ADMIN", session)

        assert sum(g.total for g in groups) == 2

    @pytest.mark.asyncio
    async def test_excludes_terminal_documents_from_queue(self, session: AsyncSession):
        from app.services.document_service import list_documents_for_staff

        dept = await create_department(session, code="TERM_QUEUE")
        dt = await create_document_type(session, dept.id, name="Terminal Queue Type")
        await create_document(session, uuid.uuid4(), dt.id, dept.id)
        await create_document(
            session,
            uuid.uuid4(),
            dt.id,
            dept.id,
            status=DocumentStatus.APPROVED_FINAL,
        )
        await create_document(
            session,
            uuid.uuid4(),
            dt.id,
            dept.id,
            status=DocumentStatus.REJECTED,
        )

        staff_groups = await list_documents_for_staff(dept.id, "STAFF", session)
        admin_groups = await list_documents_for_staff(None, "ADMIN", session)

        assert sum(g.total for g in staff_groups) == 1
        assert sum(g.total for g in admin_groups) == 1

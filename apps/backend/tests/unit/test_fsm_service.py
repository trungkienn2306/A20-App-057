"""
Unit tests for fsm_service — FSM state transitions.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import (
    create_department,
    create_document,
    create_document_type,
)
from app.exceptions.domain import (
    CommentRequiredException,
    ForbiddenException,
)
from app.models.enums import ApprovalAction, DocumentStatus
from app.schemas.document import WorkflowActionRequest
from app.services.fsm_service import process_workflow_action


class TestFSMTransitions:
    @pytest.mark.asyncio
    async def test_verified_advances_to_next_step(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_A")
        dept2 = await create_department(session, name="Dept B", code="FSM_B")
        # 2-step workflow
        from app.models.document_type import DocumentType

        dt = DocumentType(
            name="2-Step Flow",
            sla_hours=48,
            workflow_steps=[
                {"step_index": 0, "dept_id": str(dept.id), "role": "STAFF", "auto_approve_if_ai_confident": False},
                {"step_index": 1, "dept_id": str(dept2.id), "role": "APPROVER", "auto_approve_if_ai_confident": False},
            ],
        )
        session.add(dt)
        await session.commit()
        await session.refresh(dt)

        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)
        actor_id = uuid.uuid4()

        result = await process_workflow_action(
            document_id=doc.id,
            actor_id=actor_id,
            actor_role="STAFF",
            actor_dept_id=dept.id,
            payload=WorkflowActionRequest(action=ApprovalAction.VERIFIED),
            session=session,
        )

        assert result.current_step_index == 1
        assert result.current_dept_id == dept2.id
        assert result.status == DocumentStatus.ROUTED_STEP_1
        assert result.locked_by_id is None

    @pytest.mark.asyncio
    async def test_approved_on_last_step_sets_final(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_FINAL")
        dt = await create_document_type(session, dept.id)  # 1-step workflow

        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)
        actor_id = uuid.uuid4()

        result = await process_workflow_action(
            document_id=doc.id,
            actor_id=actor_id,
            actor_role="STAFF",
            actor_dept_id=dept.id,
            payload=WorkflowActionRequest(action=ApprovalAction.APPROVED),
            session=session,
        )

        assert result.status == DocumentStatus.APPROVED_FINAL

    @pytest.mark.asyncio
    async def test_rejected_sets_terminal_state(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        result = await process_workflow_action(
            document_id=doc.id,
            actor_id=uuid.uuid4(),
            actor_role="STAFF",
            actor_dept_id=dept.id,
            payload=WorkflowActionRequest(
                action=ApprovalAction.REJECTED, comment="Missing documents"
            ),
            session=session,
        )
        assert result.status == DocumentStatus.REJECTED
        assert result.locked_by_id is None

    @pytest.mark.asyncio
    async def test_staff_can_reject_pending_ai(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ_AI")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        result = await process_workflow_action(
            document_id=doc.id,
            actor_id=uuid.uuid4(),
            actor_role="STAFF",
            actor_dept_id=dept.id,
            payload=WorkflowActionRequest(
                action=ApprovalAction.REJECTED,
                comment="Manual rejection while waiting for AI",
            ),
            session=session,
        )

        assert result.status == DocumentStatus.REJECTED
        assert result.locked_by_id is None

    @pytest.mark.asyncio
    async def test_approver_can_reject_pending_ai(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ_AI_APPROVER")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        result = await process_workflow_action(
            document_id=doc.id,
            actor_id=uuid.uuid4(),
            actor_role="APPROVER",
            actor_dept_id=dept.id,
            payload=WorkflowActionRequest(
                action=ApprovalAction.REJECTED,
                comment="Approver rejection while waiting for AI",
            ),
            session=session,
        )

        assert result.status == DocumentStatus.REJECTED
        assert result.locked_by_id is None

    @pytest.mark.asyncio
    async def test_wrong_dept_cannot_reject_pending_ai(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ_AI_DEPT")
        wrong_dept = await create_department(
            session, name="Wrong Dept", code="FSM_REJ_AI_WRONG"
        )
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        with pytest.raises(ForbiddenException):
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=wrong_dept.id,
                payload=WorkflowActionRequest(
                    action=ApprovalAction.REJECTED,
                    comment="Wrong department rejection",
                ),
                session=session,
            )

    @pytest.mark.asyncio
    async def test_non_lock_holder_cannot_reject_pending_ai(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ_AI_LOCK")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        locked_by_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )
        doc.locked_by_id = locked_by_id
        session.add(doc)
        await session.commit()

        with pytest.raises(HTTPException) as exc_info:
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=dept.id,
                payload=WorkflowActionRequest(
                    action=ApprovalAction.REJECTED,
                    comment="Rejected by non-lock holder",
                ),
                session=session,
            )
        assert exc_info.value.status_code == 409

    @pytest.mark.asyncio
    async def test_reject_pending_ai_requires_comment(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ_AI_COMMENT")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        with pytest.raises(CommentRequiredException):
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=dept.id,
                payload=WorkflowActionRequest(action=ApprovalAction.REJECTED, comment=""),
                session=session,
            )

    @pytest.mark.asyncio
    async def test_pending_ai_does_not_allow_verified(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_AI_NO_VERIFY")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        with pytest.raises(HTTPException) as exc_info:
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=dept.id,
                payload=WorkflowActionRequest(action=ApprovalAction.VERIFIED),
                session=session,
            )
        assert exc_info.value.status_code == 422

    @pytest.mark.asyncio
    async def test_pending_ai_reject_ignores_reject_routing(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ_AI_ROUTE")
        from app.models.document_type import DocumentType

        dt = DocumentType(
            name="PENDING_AI Reject Routing",
            sla_hours=48,
            workflow_steps=[
                {
                    "step_order": 0,
                    "dept_id": str(dept.id),
                    "role_required": "STAFF",
                    "ai_auto_route_capable": False,
                    "on_reject": {"action": "RETURN_TO_STUDENT"},
                }
            ],
        )
        session.add(dt)
        await session.commit()
        await session.refresh(dt)
        student_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        result = await process_workflow_action(
            document_id=doc.id,
            actor_id=uuid.uuid4(),
            actor_role="STAFF",
            actor_dept_id=dept.id,
            payload=WorkflowActionRequest(
                action=ApprovalAction.REJECTED,
                comment="Manual terminal rejection",
            ),
            session=session,
        )

        assert result.status == DocumentStatus.REJECTED

    @pytest.mark.asyncio
    async def test_request_revision_requires_comment(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REV")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        with pytest.raises(CommentRequiredException):
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=dept.id,
                payload=WorkflowActionRequest(action=ApprovalAction.REQUEST_REVISION),
                session=session,
            )

    @pytest.mark.asyncio
    async def test_reject_requires_comment(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_REJ2")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        with pytest.raises(CommentRequiredException):
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=dept.id,
                payload=WorkflowActionRequest(action=ApprovalAction.REJECTED, comment=""),
                session=session,
            )

    @pytest.mark.asyncio
    async def test_wrong_dept_raises_forbidden(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_WRONG")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        # Staff from different dept tries to act
        wrong_dept_id = uuid.uuid4()
        with pytest.raises(ForbiddenException):
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=wrong_dept_id,
                payload=WorkflowActionRequest(action=ApprovalAction.VERIFIED),
                session=session,
            )

    @pytest.mark.asyncio
    async def test_action_on_terminal_state_raises(self, session: AsyncSession):
        dept = await create_department(session, code="FSM_TERM")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(
            session, student_id, dt.id, dept.id,
            status=DocumentStatus.APPROVED_FINAL,
        )

        with pytest.raises(HTTPException) as exc_info:
            await process_workflow_action(
                document_id=doc.id,
                actor_id=uuid.uuid4(),
                actor_role="STAFF",
                actor_dept_id=dept.id,
                payload=WorkflowActionRequest(action=ApprovalAction.VERIFIED),
                session=session,
            )
        assert exc_info.value.status_code == 422

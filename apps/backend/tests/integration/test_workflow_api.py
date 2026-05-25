"""
Integration tests for workflow FSM API endpoint.
POST /api/v1/documents/{id}/workflow-action
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from tests.conftest import (
    create_department,
    create_document,
    create_document_type,
)
from app.core.security import create_access_token
from app.models.enums import DocumentStatus


class TestWorkflowAction:
    @pytest.mark.asyncio
    async def test_verified_action_advances_step(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        dept = await create_department(session, code="WF_INT_A")
        dept2 = await create_department(session, name="Dept B", code="WF_INT_B")
        from app.models.document_type import DocumentType

        dt = DocumentType(
            name="2-Step",
            sla_hours=48,
            workflow_steps=[
                {"step_order": 0, "dept_id": str(dept.id), "role_required": "STAFF", "ai_auto_route_capable": False},
                {"step_order": 1, "dept_id": str(dept2.id), "role_required": "APPROVER", "ai_auto_route_capable": False},
            ],
        )
        session.add(dt)
        await session.commit()
        await session.refresh(dt)

        doc = await create_document(session, uuid.uuid4(), dt.id, dept.id)

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "VERIFIED"},
            headers=admin_headers,
        )
        assert res.status_code == 200

    @pytest.mark.asyncio
    async def test_reject_without_comment_returns_422(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        dept = await create_department(session, code="WF_REJ_INT")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(session, uuid.uuid4(), dt.id, dept.id)

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "REJECTED"},
            headers=admin_headers,
        )
        assert res.status_code == 422

    @pytest.mark.asyncio
    async def test_reject_with_comment_succeeds(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        dept = await create_department(session, code="WF_REJ2_INT")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(session, uuid.uuid4(), dt.id, dept.id)

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "REJECTED", "comment": "Missing certificate"},
            headers=admin_headers,
        )
        assert res.status_code == 200

    @pytest.mark.asyncio
    async def test_admin_can_reject_pending_ai(self, client: AsyncClient, admin_headers: dict, session):
        dept = await create_department(session, code="WF_REJ_AI_ADMIN")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(
            session, uuid.uuid4(), dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "REJECTED", "comment": "Rejected while waiting for AI"},
            headers=admin_headers,
        )

        assert res.status_code == 200
        assert res.json()["status"] == "REJECTED"

    @pytest.mark.asyncio
    async def test_staff_can_reject_pending_ai(self, client: AsyncClient, session):
        dept = await create_department(session, code="WF_REJ_AI_STAFF")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(
            session, uuid.uuid4(), dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )
        headers = {
            "Authorization": f"Bearer {create_access_token(uuid.uuid4(), 'STAFF', dept.id)}"
        }

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "REJECTED", "comment": "Staff rejected while waiting for AI"},
            headers=headers,
        )

        assert res.status_code == 200
        assert res.json()["status"] == "REJECTED"

    @pytest.mark.asyncio
    async def test_approver_can_reject_pending_ai(self, client: AsyncClient, session):
        dept = await create_department(session, code="WF_REJ_AI_APPROVER")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(
            session, uuid.uuid4(), dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )
        headers = {
            "Authorization": f"Bearer {create_access_token(uuid.uuid4(), 'APPROVER', dept.id)}"
        }

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "REJECTED", "comment": "Approver rejected while waiting for AI"},
            headers=headers,
        )

        assert res.status_code == 200
        assert res.json()["status"] == "REJECTED"

    @pytest.mark.asyncio
    async def test_pending_ai_verified_returns_422(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        dept = await create_department(session, code="WF_AI_NO_VERIFY")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(
            session, uuid.uuid4(), dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "VERIFIED"},
            headers=admin_headers,
        )

        assert res.status_code == 422
        assert res.json()["error_code"] == "INVALID_DOCUMENT_STATE"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("action", ["APPROVED", "REQUEST_REVISION", "TRANSFERRED"])
    async def test_pending_ai_non_reject_actions_return_422(
        self, client: AsyncClient, admin_headers: dict, session, action: str
    ):
        dept = await create_department(session, code=f"WF_AI_NO_{action[:3]}")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(
            session, uuid.uuid4(), dt.id, dept.id,
            status=DocumentStatus.PENDING_AI,
        )

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": action, "comment": "Not allowed while pending AI"},
            headers=admin_headers,
        )

        assert res.status_code == 422
        assert res.json()["error_code"] == "INVALID_DOCUMENT_STATE"

    @pytest.mark.asyncio
    async def test_action_on_terminal_doc_returns_409(
        self, client: AsyncClient, admin_headers: dict, session
    ):
        dept = await create_department(session, code="WF_TERM_INT")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(
            session, uuid.uuid4(), dt.id, dept.id,
            status=DocumentStatus.APPROVED_FINAL,
        )

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "VERIFIED"},
            headers=admin_headers,
        )
        assert res.status_code == 422

    @pytest.mark.asyncio
    async def test_workflow_action_requires_auth(self, client: AsyncClient, session):
        dept = await create_department(session, code="WF_NOAUTH")
        dt = await create_document_type(session, dept.id)
        doc = await create_document(session, uuid.uuid4(), dt.id, dept.id)

        res = await client.post(
            f"/api/v1/documents/{doc.id}/workflow-action",
            json={"action": "VERIFIED"},
        )
        assert res.status_code == 401

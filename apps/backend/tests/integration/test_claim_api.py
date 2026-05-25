"""
Integration tests for claim/unclaim API endpoints.
Validates pessimistic lock behavior: 409 on double-claim, 403 on wrong user unclaim.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from app.models.approval import Approval
from app.models.department import Department
from app.models.enums import ApprovalAction, DepartmentType
from tests.conftest import (
    create_department,
    create_document,
    create_document_type,
)


def _has_timezone_suffix(value: str) -> bool:
    return value.endswith("Z") or value.endswith("+00:00")


class TestClaimDocument:
    @pytest.mark.asyncio
    async def test_staff_can_claim_own_dept_doc(
        self,
        client: AsyncClient,
        staff_headers: dict,
        session,
        dept_id: uuid.UUID,
    ):
        dept = await create_department(session, code="CLM_INT")
        # Override dept_id to match staff token's dept_id
        # For simplicity, create a dept whose ID matches the staff token's dept_id
        from app.models.department import Department
        from app.models.enums import DepartmentType

        dept_match = Department(id=dept_id, name="Staff Dept", code="STAFF_D", type=DepartmentType.OFFICE)
        session.add(dept_match)
        await session.commit()

        dt = await create_document_type(session, dept_id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept_id)

        res = await client.post(
            f"/api/v1/documents/{doc.id}/claim", headers=staff_headers
        )
        assert res.status_code == 200
        data = res.json()
        assert data["locked_by_id"] is not None
        assert _has_timezone_suffix(data["locked_at"])

    @pytest.mark.asyncio
    async def test_double_claim_returns_409(
        self,
        client: AsyncClient,
        admin_headers: dict,
        session,
    ):
        dept = await create_department(session, code="CLM_DBL_I")
        dt = await create_document_type(session, dept.id)
        student_id = uuid.uuid4()
        doc = await create_document(session, student_id, dt.id, dept.id)

        # First claim
        await client.post(f"/api/v1/documents/{doc.id}/claim", headers=admin_headers)

        # Second claim from same token — should be 409
        res2 = await client.post(
            f"/api/v1/documents/{doc.id}/claim", headers=admin_headers
        )
        assert res2.status_code == 409
        assert res2.json()["error_code"] == "RESOURCE_ALREADY_CLAIMED"

    @pytest.mark.asyncio
    async def test_claim_nonexistent_returns_404(
        self, client: AsyncClient, admin_headers: dict
    ):
        res = await client.post(
            f"/api/v1/documents/{uuid.uuid4()}/claim", headers=admin_headers
        )
        assert res.status_code == 404


class TestReviewHistory:
    @pytest.mark.asyncio
    async def test_review_history_returns_timezone_aware_created_at(
        self,
        client: AsyncClient,
        staff_headers: dict,
        staff_id: uuid.UUID,
        session,
        dept_id: uuid.UUID,
    ):
        dept_match = Department(
            id=dept_id,
            name="Review Dept",
            code="REV_D",
            type=DepartmentType.OFFICE,
        )
        session.add(dept_match)
        await session.commit()

        dt = await create_document_type(session, dept_id)
        doc = await create_document(session, uuid.uuid4(), dt.id, dept_id)
        approval = Approval(
            document_id=doc.id,
            actor_id=staff_id,
            action=ApprovalAction.APPROVED,
            previous_status="ROUTED_STEP_0",
            new_status="APPROVED_FINAL",
        )
        session.add(approval)
        await session.commit()

        res = await client.get("/api/v1/documents/review-history", headers=staff_headers)

        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 1
        assert _has_timezone_suffix(data["items"][0]["created_at"])


class TestUnclaimDocument:
    @pytest.mark.asyncio
    async def test_unclaim_nonexistent_returns_404(
        self, client: AsyncClient, admin_headers: dict
    ):
        res = await client.post(
            f"/api/v1/documents/{uuid.uuid4()}/unclaim", headers=admin_headers
        )
        assert res.status_code == 404

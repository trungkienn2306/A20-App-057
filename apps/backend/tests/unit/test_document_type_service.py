"""
Unit tests for document_type_service — workflow validation.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import create_department
from app.exceptions.domain import WorkflowValidationException
from app.schemas.document_type import DocumentTypeCreate, WorkflowUpdateRequest
from app.services.document_type_service import (
    create_document_type as svc_create,
    update_workflow,
)


class TestCreateDocumentType:
    @pytest.mark.asyncio
    async def test_creates_with_valid_workflow(self, session: AsyncSession):
        dept = await create_department(session, code="DT_A")
        payload = DocumentTypeCreate(
            name="Test Doc Type",
            sla_hours=48,
            workflow_steps=[
                {
                    "step_index": 0,
                    "dept_id": str(dept.id),
                    "role": "STAFF",
                    "auto_approve_if_ai_confident": False,
                }
            ],
        )
        dt = await svc_create(payload, session)
        assert dt.id is not None
        assert dt.sla_hours == 48
        assert len(dt.workflow_steps) == 1

    @pytest.mark.asyncio
    async def test_creates_without_workflow_for_later_configuration(self, session: AsyncSession):
        payload = DocumentTypeCreate(
            name="Draft Doc Type",
            sla_hours=48,
            workflow_steps=[],
        )

        dt = await svc_create(payload, session)

        assert dt.id is not None
        assert dt.workflow_steps == []


class TestUpdateWorkflow:
    @pytest.mark.asyncio
    async def test_valid_workflow_updates_successfully(self, session: AsyncSession):
        dept = await create_department(session, code="WF_A")
        dept2 = await create_department(session, name="B Dept", code="WF_B")

        payload = DocumentTypeCreate(
            name="Multi-step",
            sla_hours=72,
            workflow_steps=[
                {"step_index": 0, "dept_id": str(dept.id), "role": "STAFF", "auto_approve_if_ai_confident": False}
            ],
        )
        dt = await svc_create(payload, session)

        # Add a second step
        wf_request = WorkflowUpdateRequest(
            workflow_steps=[
                {"step_index": 0, "dept_id": str(dept.id), "role": "STAFF", "auto_approve_if_ai_confident": False},
                {"step_index": 1, "dept_id": str(dept2.id), "role": "APPROVER", "auto_approve_if_ai_confident": False},
            ]
        )
        updated = await update_workflow(dt.id, wf_request, session)
        assert len(updated.workflow_steps) == 2

    @pytest.mark.asyncio
    async def test_unknown_dept_id_raises_validation_error(self, session: AsyncSession):
        dept = await create_department(session, code="WF_UNK")
        payload = DocumentTypeCreate(
            name="Test",
            sla_hours=24,
            workflow_steps=[
                {"step_index": 0, "dept_id": str(dept.id), "role": "STAFF", "auto_approve_if_ai_confident": False}
            ],
        )
        dt = await svc_create(payload, session)

        ghost_id = uuid.uuid4()
        wf_request = WorkflowUpdateRequest(
            workflow_steps=[
                {"step_index": 0, "dept_id": str(ghost_id), "role": "STAFF", "auto_approve_if_ai_confident": False}
            ]
        )
        with pytest.raises(WorkflowValidationException):
            await update_workflow(dt.id, wf_request, session)

    @pytest.mark.asyncio
    async def test_non_sequential_step_index_raises(self):
        """WorkflowUpdateRequest itself validates step_index continuity."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            WorkflowUpdateRequest(
                workflow_steps=[
                    {"step_index": 0, "dept_id": str(uuid.uuid4()), "role": "STAFF", "auto_approve_if_ai_confident": False},
                    {"step_index": 5, "dept_id": str(uuid.uuid4()), "role": "STAFF", "auto_approve_if_ai_confident": False},
                ]
            )

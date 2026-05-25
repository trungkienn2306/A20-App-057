"""Tests for timezone-aware datetime defaults."""

import uuid
from datetime import timezone

from app.core.datetime_utils import utc_now
from app.models.approval import Approval
from app.models.department import Department
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.enums import ApprovalAction, DepartmentType as DepartmentKind
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationType


def _assert_utc_aware(value):
    assert value.tzinfo is not None
    assert value.utcoffset() == timezone.utc.utcoffset(value)


def test_model_datetime_defaults_are_utc_aware():
    user_id = uuid.uuid4()
    document_id = uuid.uuid4()
    document_type_id = uuid.uuid4()

    models = [
        Document(
            student_id=user_id,
            doc_type_id=document_type_id,
            sla_deadline=utc_now(),
        ),
        Notification(
            user_id=user_id,
            type=NotificationType.SYSTEM,
            title="System notice",
            body="Body",
        ),
        Approval(
            document_id=document_id,
            actor_id=user_id,
            action=ApprovalAction.APPROVED,
        ),
        User(
            email="datetime-defaults@example.com",
            hashed_password="hashed",
            full_name="Datetime Defaults",
        ),
        Department(
            name="Datetime Defaults Department",
            code="DT_DEF",
            type=DepartmentKind.OFFICE,
        ),
        DocumentType(
            name="Datetime Defaults Document",
            workflow_steps=[],
        ),
    ]

    for model in models:
        _assert_utc_aware(model.created_at)

    _assert_utc_aware(models[0].updated_at)
    _assert_utc_aware(models[3].updated_at)
    _assert_utc_aware(models[5].updated_at)

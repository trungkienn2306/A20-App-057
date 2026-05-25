"""Seed canonical document type form_schema.

Revision ID: 0008
Revises: 0007
Create Date: 2026-04-25
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


LEAVE_REQUEST_ID = "00000000-0000-0000-0001-000000000001"
STUDENT_CONFIRMATION_ID = "00000000-0000-0000-0001-000000000002"
GRADE_APPEAL_ID = "00000000-0000-0000-0001-000000000003"

LEAVE_REQUEST_SCHEMA = {
    "fields": [
        {
            "id": "ly_do",
            "label": "Lý do nghỉ học",
            "type": "PARAGRAPH",
            "required": True,
        },
        {
            "id": "thoi_gian_nghi",
            "label": "Thời gian dự kiến nghỉ",
            "type": "SHORT_TEXT",
            "required": True,
        },
        {
            "id": "so_dien_thoai",
            "label": "Số điện thoại liên hệ",
            "type": "SHORT_TEXT",
            "required": True,
        },
    ]
}

STUDENT_CONFIRMATION_SCHEMA = {
    "fields": [
        {
            "id": "muc_dich",
            "label": "Mục đích xác nhận",
            "type": "DROPDOWN",
            "required": True,
            "options": ["Vay vốn ngân hàng", "Xin việc làm thêm", "Làm hộ chiếu", "Khác"],
        }
    ]
}

GRADE_APPEAL_SCHEMA = {
    "fields": [
        {
            "id": "mon_hoc",
            "label": "Môn học khiếu nại",
            "type": "SHORT_TEXT",
            "required": True,
        },
        {
            "id": "diem_hien_tai",
            "label": "Điểm hiện tại",
            "type": "NUMBER",
            "required": True,
        },
        {
            "id": "ly_do_khieu_nai",
            "label": "Lý do khiếu nại",
            "type": "PARAGRAPH",
            "required": True,
        },
    ]
}


def _update_schema(doc_type_id: str, schema: dict[str, object]) -> None:
    op.execute(
        sa.text(
            """
            UPDATE document_types
            SET form_schema = CAST(:schema AS jsonb), updated_at = now()
            WHERE id = CAST(:doc_type_id AS uuid)
              AND (
                  form_schema IS NULL
                  OR form_schema->'fields' IS NULL
                  OR jsonb_typeof(form_schema->'fields') <> 'array'
                  OR (
                      jsonb_typeof(form_schema->'fields') = 'array'
                      AND jsonb_array_length(form_schema->'fields') = 0
                  )
              )
            """
        ).bindparams(
            schema=json.dumps(schema, ensure_ascii=False),
            doc_type_id=doc_type_id,
        )
    )


def upgrade() -> None:
    _update_schema(LEAVE_REQUEST_ID, LEAVE_REQUEST_SCHEMA)
    _update_schema(STUDENT_CONFIRMATION_ID, STUDENT_CONFIRMATION_SCHEMA)
    _update_schema(GRADE_APPEAL_ID, GRADE_APPEAL_SCHEMA)


def downgrade() -> None:
    pass

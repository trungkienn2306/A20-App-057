"""Unit tests for helper logic in documents API module."""

from __future__ import annotations

import pytest

from app.api.v1.documents import (
    _close_multipart_files,
    _extract_file_upload_field_configs,
    _extract_file_upload_field_ids,
    get_document,
)
from app.core.security import UserContext
from app.schemas.document import FormFieldSchema, FormSchema
from app.schemas.document import DocumentDetail, WorkflowProgressInfo
from app.services.auth_guard import ValidationException
from app.services.form_validator_service import validate_form_data


def test_extract_file_upload_field_ids_accepts_formschema_model() -> None:
    form_schema = FormSchema(
        fields=[
            FormFieldSchema(
                id="attachment",
                type="FILE_UPLOAD",
                label="Attachment",
                required=True,
                allow_multiple=True,
            ),
            FormFieldSchema(
                id="full_name",
                type="SHORT_TEXT",
                label="Full Name",
                required=True,
            ),
        ]
    )

    file_ids = _extract_file_upload_field_ids(form_schema)
    assert file_ids == ["attachment"]


def test_extract_file_upload_field_configs_accepts_formschema_model() -> None:
    form_schema = FormSchema(
        fields=[
            FormFieldSchema(
                id="single_file",
                type="FILE_UPLOAD",
                label="Single",
                allow_multiple=False,
            ),
            FormFieldSchema(
                id="multi_files",
                type="FILE_UPLOAD",
                label="Multi",
                allow_multiple=True,
            ),
        ]
    )

    file_configs = _extract_file_upload_field_configs(form_schema)
    assert file_configs == [("single_file", False), ("multi_files", True)]


class _DummyUploadFile:
    def __init__(self, fail_on_close: bool = False) -> None:
        self.fail_on_close = fail_on_close
        self.close_calls = 0

    async def close(self) -> None:
        self.close_calls += 1
        if self.fail_on_close:
            raise RuntimeError("close failed")


@pytest.mark.anyio
async def test_close_multipart_files_closes_all_handles_best_effort() -> None:
    file_a = _DummyUploadFile()
    file_b = _DummyUploadFile(fail_on_close=True)
    file_c = _DummyUploadFile()

    await _close_multipart_files([file_a, file_b, file_c])  # type: ignore[arg-type]

    assert file_a.close_calls == 1
    assert file_b.close_calls == 1
    assert file_c.close_calls == 1


@pytest.mark.anyio
async def test_get_document_presign_keeps_raw_url_when_list_item_fails(monkeypatch) -> None:
    import uuid

    from app.api.v1 import documents as documents_api

    document_id = uuid.uuid4()
    detail = DocumentDetail(
        id=document_id,
        status="ROUTED_STEP_0",
        doc_type_id=uuid.uuid4(),
        doc_type_name="Test",
        file_url=None,
        form_data={
            "attachments": [
                "http://minio.local/raw-1.pdf",
                "http://minio.local/raw-2.pdf",
            ]
        },
        form_schema=FormSchema(
            fields=[
                FormFieldSchema(
                    id="attachments",
                    type="FILE_UPLOAD",
                    label="Attachments",
                    allow_multiple=True,
                )
            ]
        ),
        workflow_progress=WorkflowProgressInfo(
            current_step=0,
            total_steps=1,
            current_dept_name="Dept",
        ),
        ai_analysis=None,
        extracted_data=None,
        external_context=None,
        locked_by=None,
        routing_history=[],
        created_at="2026-04-22T00:00:00",
    )

    async def _fake_get_document_detail(**_kwargs):
        return detail

    async def _fake_generate_presigned_url(_self, url: str, expires_in: int = 3600) -> str:
        if "raw-1" in url:
            raise RuntimeError("presign failed")
        return f"{url}?signed={expires_in}"

    monkeypatch.setattr(
        documents_api.document_service,
        "get_document_detail",
        _fake_get_document_detail,
    )
    monkeypatch.setattr(
        documents_api.StorageService,
        "generate_presigned_url",
        _fake_generate_presigned_url,
    )

    result = await get_document(
        document_id=document_id,
        current_user=UserContext(id=uuid.uuid4(), role="STUDENT", dept_id=None),
        session=None,  # not used because service call is monkeypatched
    )

    assert result.form_data is not None
    assert result.form_data["attachments"] == [
        "http://minio.local/raw-1.pdf",
        "http://minio.local/raw-2.pdf?signed=3600",
    ]


def test_validate_form_data_accepts_formschema_model() -> None:
    schema = FormSchema(
        fields=[
            FormFieldSchema(
                id="attachments",
                type="FILE_UPLOAD",
                label="Attachments",
                required=True,
                allow_multiple=True,
            )
        ]
    )

    validate_form_data({"attachments": ["http://example.com/a.pdf"]}, schema)


def test_validate_form_data_rejects_invalid_type_from_formschema_model() -> None:
    schema = FormSchema(
        fields=[
            FormFieldSchema(
                id="attachments",
                type="FILE_UPLOAD",
                label="Attachments",
                required=True,
                allow_multiple=True,
            )
        ]
    )

    with pytest.raises(ValidationException):
        validate_form_data({"attachments": "http://example.com/a.pdf"}, schema)

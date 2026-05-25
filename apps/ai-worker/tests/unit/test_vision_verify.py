from __future__ import annotations

import importlib
import os
import sys
from types import SimpleNamespace

import httpx
import numpy as np
import pytest


_STAGES_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "src", "vision stages")
)
if _STAGES_DIR not in sys.path:
    sys.path.insert(0, _STAGES_DIR)

vision_verify = importlib.import_module("LLM_verify_file")


def test_format_result_handles_empty_issue_lists() -> None:
    result = vision_verify._format_result(
        {
            "confidence_percent": 91,
            "completeness_percent": 100,
            "structure_match": "KHOP_HOAN_TOAN",
            "status": "DAY_DU",
            "structure_issues": [],
            "missing_fields": [],
            "summary": "Ho so hop le.",
        }
    )

    assert "**Độ tin cậy:** 91%" in result
    assert "**Trường chưa điền:**" in result
    assert "- Không có" in result


def test_text_precheck_separates_structure_from_missing_fields() -> None:
    sample_text = """
    DON XIN DI NUOC NGOAI
    Ho va ten: ................................ Nam/nu: ................................
    Ngay thang nam sinh: ................................
    Nganh: ................................
    Thoi gian tu: ................................ den ................................
    """.strip()
    upload_text = """
    DON XIN DI NUOC NGOAI
    Ho va ten: Nguyen Van An ................. Nam/nu: Nam ..............................
    Ngay thang nam sinh: ................................
    Nganh: Khoa hoc may tinh .................
    Thoi gian tu: 01/09/2026 ................ den 01/03/2027 ...........................
    """.strip()

    precheck = vision_verify._derive_text_precheck(upload_text, sample_text)

    assert precheck is not None
    assert precheck["structure_match"] == "KHOP_HOAN_TOAN"
    assert precheck["structure_issues"] == []
    assert precheck["status"] == "THIEU_THONG_TIN"
    assert [item["field"] for item in precheck["missing_fields"]] == ["Ngay thang nam sinh"]


def test_merge_precheck_removes_hallucinated_structure_issues() -> None:
    sample_text = """
    Ho va ten: ................................ Nam/nu: ................................
    Nganh: ................................
    """.strip()
    upload_text = """
    Ho va ten: Nguyen Van An ................. Nam/nu: Nam ..............................
    Nganh: ................................
    """.strip()
    precheck = vision_verify._derive_text_precheck(upload_text, sample_text)

    merged = vision_verify._merge_model_with_text_precheck(
        {
            "confidence_percent": 95,
            "completeness_percent": 100,
            "structure_match": "LECH_MOT_PHAN",
            "status": "THIEU_THONG_TIN",
            "accepted": False,
            "structure_issues": [{"field": "Ho va ten", "detail": "Chi co dau cham"}],
            "missing_fields": [
                {"field": "Nganh", "detail": "Chi co dau cham"},
                {"field": "Email", "detail": "Model tu suy dien"},
            ],
            "summary": "Can bo sung.",
        },
        precheck,
    )

    assert merged["structure_match"] == "KHOP_HOAN_TOAN"
    assert merged["structure_issues"] == []
    assert merged["accepted"] is False
    assert merged["status"] == "THIEU_THONG_TIN"
    assert merged["missing_fields"] == [{"field": "Nganh", "detail": "Chưa được điền hoặc chỉ có ký tự placeholder."}]


def test_verify_file_falls_back_to_text_precheck_on_retryable_openai_error(monkeypatch) -> None:
    class FailingCompletions:
        def create(self, **kwargs):
            raise httpx.TimeoutException("slow")

    client = SimpleNamespace(chat=SimpleNamespace(completions=FailingCompletions()))
    monkeypatch.setattr(vision_verify, "_get_client", lambda: client)
    page = np.zeros((32, 32, 3), dtype=np.uint8)
    sample_text = """
    Ho va ten: ................................ Nam/nu: ................................
    Nganh: ................................
    """.strip()
    upload_text = """
    Ho va ten: Nguyen Van An ................. Nam/nu: Nam ..............................
    Nganh: ................................
    """.strip()

    result = vision_verify.verify_file(
        [page],
        [page],
        upload_text=upload_text,
        sample_text=sample_text,
    )

    assert result["structure_match"] == "KHOP_HOAN_TOAN"
    assert result["structure_issues"] == []
    assert result["status"] == "THIEU_THONG_TIN"
    assert result["accepted"] is False
    assert result["missing_fields"] == [
        {"field": "Nganh", "detail": "Chưa được điền hoặc chỉ có ký tự placeholder."}
    ]
    assert result["summary"] == "OpenAI vision tạm thời không khả dụng; kết quả dựa trên text layer PDF."


def test_verify_file_does_not_accept_text_precheck_fallback(monkeypatch) -> None:
    class FailingCompletions:
        def create(self, **kwargs):
            raise httpx.TimeoutException("slow")

    client = SimpleNamespace(chat=SimpleNamespace(completions=FailingCompletions()))
    monkeypatch.setattr(vision_verify, "_get_client", lambda: client)
    page = np.zeros((32, 32, 3), dtype=np.uint8)
    sample_text = "Ho va ten: ................................"
    upload_text = "Ho va ten: Nguyen Van An"

    result = vision_verify.verify_file(
        [page],
        [page],
        upload_text=upload_text,
        sample_text=sample_text,
    )

    assert result["accepted"] is False
    assert result["status"] == "THIEU_THONG_TIN"
    assert result["completeness_percent"] == 85


def test_verify_file_does_not_apply_signature_checks_to_text_fallback(monkeypatch) -> None:
    class FailingCompletions:
        def create(self, **kwargs):
            raise httpx.TimeoutException("slow")

    client = SimpleNamespace(chat=SimpleNamespace(completions=FailingCompletions()))
    monkeypatch.setattr(vision_verify, "_get_client", lambda: client)
    monkeypatch.setattr(
        vision_verify,
        "_derive_signature_checks",
        lambda *args, **kwargs: [
            {"field": "Chu ky nguoi lam don", "detail": "Chưa có dấu hiệu đã ký tại vị trí bắt buộc."}
        ],
    )
    page = np.zeros((32, 32, 3), dtype=np.uint8)
    sample_text = "Ho va ten: ................................"
    upload_text = "Ho va ten: Nguyen Van An"

    result = vision_verify.verify_file(
        [page],
        [page],
        upload_text=upload_text,
        sample_text=sample_text,
    )

    assert result["summary"] == "OpenAI vision tạm thời không khả dụng; kết quả dựa trên text layer PDF."
    assert result.get("signature_checks", []) == []


def test_verify_file_wraps_http_timeout_as_retryable(monkeypatch) -> None:
    class FailingCompletions:
        def create(self, **kwargs):
            raise httpx.TimeoutException("slow")

    client = SimpleNamespace(chat=SimpleNamespace(completions=FailingCompletions()))
    monkeypatch.setattr(vision_verify, "_get_client", lambda: client)

    page = np.zeros((32, 32, 3), dtype=np.uint8)

    with pytest.raises(vision_verify.RetryableVisionVerifyError, match="OpenAI vision request failed"):
        vision_verify.verify_file([page], [page])


def test_get_client_rejects_missing_api_key_as_permanent(monkeypatch) -> None:
    monkeypatch.setattr(vision_verify, "OPENAI_API_KEY", "")

    with pytest.raises(vision_verify.PermanentVisionVerifyError, match="OPENAI_API_KEY"):
        vision_verify._get_client()



def test_verify_file_wraps_invalid_model_json_as_retryable(monkeypatch) -> None:
    class Completions:
        def create(self, **kwargs):
            message = SimpleNamespace(content="not-json")
            choice = SimpleNamespace(message=message)
            return SimpleNamespace(choices=[choice])

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    monkeypatch.setattr(vision_verify, "_get_client", lambda: client)

    page = np.zeros((32, 32, 3), dtype=np.uint8)

    with pytest.raises(vision_verify.RetryableVisionVerifyError, match="Invalid OpenAI vision response"):
        vision_verify.verify_file([page], [page])


def test_run_rejects_empty_pages_as_permanent() -> None:
    page = np.zeros((32, 32, 3), dtype=np.uint8)

    with pytest.raises(vision_verify.PermanentVisionVerifyError, match="upload rong"):
        vision_verify.run([], [page])
    with pytest.raises(vision_verify.PermanentVisionVerifyError, match="mau rong"):
        vision_verify.run([page], [])


def test_image_data_url_rejects_invalid_image_as_permanent(monkeypatch) -> None:
    monkeypatch.setattr(vision_verify.cv2, "imencode", lambda *args, **kwargs: (False, None))

    with pytest.raises(vision_verify.PermanentVisionVerifyError, match="encode"):
        vision_verify._image_data_url(np.zeros((32, 32, 3), dtype=np.uint8))


def test_verify_file_marks_missing_signature_as_not_accepted(monkeypatch) -> None:
    class Completions:
        def create(self, **kwargs):
            payload = '{"confidence_percent": 90, "completeness_percent": 100, "structure_match": "KHOP_HOAN_TOAN", "status": "DAY_DU", "accepted": true, "structure_issues": [], "missing_fields": [], "summary": "Hop le."}'
            message = SimpleNamespace(content=payload)
            choice = SimpleNamespace(message=message)
            return SimpleNamespace(choices=[choice])

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    monkeypatch.setattr(vision_verify, "_get_client", lambda: client)
    monkeypatch.setattr(
        vision_verify,
        "_derive_signature_checks",
        lambda *args, **kwargs: [
            {"field": "Chu ky nguoi lam don", "detail": "Chưa có dấu hiệu đã ký tại vị trí bắt buộc."}
        ],
    )

    page = np.zeros((32, 32, 3), dtype=np.uint8)
    result = vision_verify.verify_file([page], [page])

    assert result["accepted"] is False
    assert result["status"] == "THIEU_THONG_TIN"
    assert result["completeness_percent"] == 85



def test_run_uses_formatted_result_and_accept_flag(monkeypatch) -> None:
    monkeypatch.setattr(
        vision_verify,
        "verify_file",
        lambda upload_pages, sample_pages, **kwargs: {
            "confidence_percent": 78,
            "completeness_percent": 65,
            "structure_match": "LECH_MOT_PHAN",
            "status": "THIEU_THONG_TIN",
            "accepted": False,
            "structure_issues": [{"field": "Muc 2", "detail": "Sai nhan"}],
            "missing_fields": [{"field": "Ho ten", "detail": "De trong"}],
            "summary": "Can bo sung thong tin.",
        },
    )

    sample_page = np.zeros((32, 32, 3), dtype=np.uint8)
    result = vision_verify.run([sample_page], [sample_page], upload_text="a", sample_text="b")

    assert result["accepted"] is False
    assert "Muc 2" in result["result"]
    assert "Ho ten" in result["result"]
    assert result["OCR_upload_confidence"] == -1.0
    assert result["OCR_sample_confidence"] == -1.0


def test_signature_check_marks_missing_signature() -> None:
    sample_page = np.full((120, 200, 3), 255, dtype=np.uint8)
    upload_page = sample_page.copy()

    sample_page[70:95, 20:120] = 0

    result = vision_verify._derive_signature_checks(
        [upload_page],
        [sample_page],
        [{"anchors": [{"text": "Nguoi lam don", "bbox": {"x0": 0.1, "y0": 0.55, "x1": 0.6, "y1": 0.8}}]}],
        [{"anchors": [{"text": "Nguoi lam don", "bbox": {"x0": 0.1, "y0": 0.55, "x1": 0.6, "y1": 0.8}}]}],
    )

    assert result == [
        {"field": "Chu ky nguoi lam don", "detail": "Chưa có dấu hiệu đã ký tại vị trí bắt buộc."}
    ]


def test_signature_check_detects_signature_above_anchor() -> None:
    sample_page = np.full((160, 200, 3), 255, dtype=np.uint8)
    upload_page = sample_page.copy()

    upload_page[72:78, 50:140] = 0

    result = vision_verify._derive_signature_checks(
        [upload_page],
        [sample_page],
        [{"anchors": [{"text": "Nguoi lam don", "bbox": {"x0": 0.35, "y0": 0.55, "x1": 0.75, "y1": 0.65}}]}],
        [{"anchors": [{"text": "Nguoi lam don", "bbox": {"x0": 0.35, "y0": 0.55, "x1": 0.75, "y1": 0.65}}]}],
    )

    assert result == [
        {"field": "Chu ky nguoi lam don", "detail": "Đã có dấu hiệu đã ký."}
    ]


def test_signature_header_text_is_not_treated_as_signed() -> None:
    assert vision_verify._has_visible_signature_mark(
        np.full((40, 120, 3), 255, dtype=np.uint8),
        np.full((40, 120, 3), 255, dtype=np.uint8),
        "Y kien cua phu huynh Nguoi lam don",
        "Y kien cua phu huynh Nguoi lam don",
    ) is False

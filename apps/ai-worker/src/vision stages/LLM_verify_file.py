# -*- coding: utf-8 -*-
"""
LLM Verify File: compare upload document against sample document with OpenAI vision.

Current flow:
  - upload_pages : list[np.ndarray] from preprocess.run(upload_path)
  - sample_pages : list[np.ndarray] from preprocess.run(sample_path)
  - optional PDF text precheck to lock structure and field names
  - model        : gpt-5

Output:
  - dict with legacy-compatible "result" text plus "accepted" boolean

CLI:
  cd apps/ai-worker
  py src/vision stages/LLM_verify_file.py <upload_path> <sample_path>
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import unicodedata
from typing import Any

import cv2
import httpx
import numpy as np
from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)
from src.vision_exceptions import PermanentVisionVerifyError, RetryableVisionVerifyError

# Load .env from repo root
load_dotenv(os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".env")))

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
OPENAI_MODEL = "gpt-5"
VERIFY_DOCUMENT_TIMEOUT_SECONDS = max(15.0, float(os.getenv("VERIFY_DOCUMENT_TIMEOUT_SECONDS", "150")))
OPENAI_HTTP_TIMEOUT_SECONDS = max(10.0, VERIFY_DOCUMENT_TIMEOUT_SECONDS - 10.0)

_FIELD_PAIR_RE = re.compile(
    r"(?P<label>[^:\n]{2,80}?):\s*(?P<value>.*?)(?=(?:\s{2,}[^\n:]{2,80}:)|$)",
    re.UNICODE,
)
_LETTER_RE = re.compile(r"[A-Za-z\u00C0-\u1EF9]", re.UNICODE)
_MISSING_SIGNATURE_DETAIL = "Ch\u01B0a c\u00F3 d\u1EA5u hi\u1EC7u \u0111\u00E3 k\u00FD t\u1EA1i v\u1ECB tr\u00ED b\u1EAFt bu\u1ED9c."


SYSTEM_PROMPT = """
Bạn là trợ lý thẩm định hồ sơ sinh viên.
Nhiệm vụ là so sánh 2 tài liệu cùng loại:
- Tài liệu UPLOAD: sinh viên nộp
- Tài liệu SAMPLE: biểu mẫu chuẩn/mẫu tham chiếu

Đánh giá theo ngữ nghĩa, không bắt lỗi vì khác xuống dòng, căn lề, cỡ heading, hoặc sai lệch OCR nhỏ.

Nguyên tắc quan trọng:
- Nếu UPLOAD và SAMPLE dùng cùng mẫu biểu, thì "structure_match" phải là KHOP_HOAN_TOAN
  hoặc LECH_MOT_PHAN chỉ khi thật sự thiếu/mất nhãn trường, sai bố cục logic, hoặc sai loại đơn.
- Trường để trống, chỉ có dấu chấm, hoặc chưa được điền là "missing_fields", KHÔNG phải "structure_issues".
- Không được suy diễn thêm field nếu field đó không có trong SAMPLE.
- Mọi mô tả trong JSON phải viết bằng tiếng Việt có dấu.

Trả về JSON hợp lệ, không thêm markdown, không thêm giải thích ngoài JSON.
""".strip()

USER_PROMPT = """
Hãy so sánh bộ ảnh tài liệu UPLOAD với bộ ảnh tài liệu SAMPLE.

Quy tắc:
- Bỏ qua khác biệt nhỏ do OCR/vision gây ra nếu ngữ nghĩa vẫn giống nhau.
- Chỉ đánh dấu lỗi cấu trúc khi thiếu hẳn một mục/trường quan trọng, sai loại biểu mẫu, hoặc sai vị trí logic rõ ràng.
- "missing_fields" chỉ liệt kê các trường trong upload chưa được điền, để trống, hoặc không xác định được.
- accepted=true chỉ khi upload đúng mẫu và không thiếu thông tin quan trọng.
- Nếu một trường có nhãn trong SAMPLE và UPLOAD nhưng giá trị ở UPLOAD để trống, hãy đưa vào "missing_fields".
- Không đưa một field vào "structure_issues" chỉ vì field đó chưa được điền.
- Phần "summary" và mọi "detail" phải viết bằng tiếng Việt có dấu.

Trả về đúng schema JSON này:
{
  "confidence_percent": 0,
  "completeness_percent": 0,
  "structure_match": "KHOP_HOAN_TOAN | LECH_MOT_PHAN | THIEU_PHAN",
  "status": "DAY_DU | THIEU_THONG_TIN",
  "accepted": true,
  "structure_issues": [{"field": "string", "detail": "string"}],
  "missing_fields": [{"field": "string", "detail": "string"}],
  "summary": "2-3 cau ngan"
}
""".strip()


def _get_client() -> OpenAI:
    if not OPENAI_API_KEY:
        raise PermanentVisionVerifyError(
            "Thiếu OPENAI_API_KEY. Đặt biến môi trường OPENAI_API_KEY trong apps/ai-worker/.env.",
            error_code="missing_api_key",
        )
    return OpenAI(
        api_key=OPENAI_API_KEY,
        http_client=httpx.Client(trust_env=False, timeout=OPENAI_HTTP_TIMEOUT_SECONDS),
    )


def _resize_page(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    if max(h, w) <= 1800:
        return img
    scale = 1800 / max(h, w)
    return cv2.resize(img, (int(w * scale), int(h * scale)))


def _image_data_url(img: np.ndarray) -> str:
    resized = _resize_page(img)
    ok, buf = cv2.imencode(".jpg", resized, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise PermanentVisionVerifyError("Không thể encode ảnh sang JPEG", error_code="jpeg_encode_failed")
    image_b64 = base64.b64encode(buf.tobytes()).decode("utf-8")
    return f"data:image/jpeg;base64,{image_b64}"


def _append_labeled_pages(content: list[dict[str, Any]], label: str, pages: list[np.ndarray]) -> None:
    content.append({"type": "text", "text": f"{label} ({len(pages)} trang):"})
    for index, page in enumerate(pages, start=1):
        content.append({"type": "text", "text": f"{label} - Trang {index}"})
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": _image_data_url(page), "detail": "high"},
            }
        )


def _extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    return json.loads(text)


def _normalize_items(items: Any) -> list[dict[str, str]]:
    if not isinstance(items, list):
        return []
    normalized = []
    for item in items:
        if not isinstance(item, dict):
            continue
        field = str(item.get("field", "")).strip() or "Không rõ"
        detail = str(item.get("detail", "")).strip() or "Không có mô tả"
        normalized.append({"field": field, "detail": detail})
    return normalized


def _slugify_label(label: str) -> str:
    normalized = unicodedata.normalize("NFKD", label)
    ascii_only = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    ascii_only = ascii_only.lower()
    ascii_only = re.sub(r"[^a-z0-9]+", " ", ascii_only)
    return re.sub(r"\s+", " ", ascii_only).strip()


def _clean_label(label: str) -> str:
    cleaned = re.sub(r"\s+", " ", label).strip(" .-_\t")
    return cleaned


def _clean_value(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value).strip()
    return cleaned


def _looks_like_placeholder(value: str) -> bool:
    stripped = re.sub(r"[.\-_/|,;:()\[\]\s]+", "", value)
    return not bool(_LETTER_RE.search(stripped) or re.search(r"\d", stripped))


def _extract_field_pairs_from_text(text: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if ":" not in line:
            continue
        for match in _FIELD_PAIR_RE.finditer(line):
            label = _clean_label(match.group("label"))
            value = _clean_value(match.group("value"))
            if len(label) < 2 or not _LETTER_RE.search(label):
                continue
            pairs.append((label, value))
    return pairs


def _to_field_map(pairs: list[tuple[str, str]]) -> dict[str, dict[str, str]]:
    field_map: dict[str, dict[str, str]] = {}
    for label, value in pairs:
        key = _slugify_label(label)
        if not key:
            continue
        current = field_map.get(key)
        if current is None:
            field_map[key] = {"label": label, "value": value}
            continue
        if _looks_like_placeholder(current["value"]) and not _looks_like_placeholder(value):
            field_map[key] = {"label": label, "value": value}
    return field_map


def _derive_structure_match(sample_keys: set[str], upload_keys: set[str]) -> str:
    if not sample_keys or not upload_keys:
        return "LECH_MOT_PHAN"
    overlap = sample_keys & upload_keys
    sample_ratio = len(overlap) / len(sample_keys)
    upload_ratio = len(overlap) / len(upload_keys)
    if sample_ratio >= 0.9 and upload_ratio >= 0.9:
        return "KHOP_HOAN_TOAN"
    if sample_ratio >= 0.6 and upload_ratio >= 0.6:
        return "LECH_MOT_PHAN"
    return "THIEU_PHAN"


def _derive_text_precheck(upload_text: str | None, sample_text: str | None) -> dict[str, Any] | None:
    if not upload_text or not sample_text:
        return None

    sample_map = _to_field_map(_extract_field_pairs_from_text(sample_text))
    upload_map = _to_field_map(_extract_field_pairs_from_text(upload_text))
    if not sample_map or not upload_map:
        return None

    sample_keys = set(sample_map)
    upload_keys = set(upload_map)
    overlap = sample_keys & upload_keys

    structure_match = _derive_structure_match(sample_keys, upload_keys)
    structure_issues: list[dict[str, str]] = []
    if structure_match != "KHOP_HOAN_TOAN":
        for key in sorted(sample_keys - upload_keys):
            structure_issues.append(
                {
                    "field": sample_map[key]["label"],
                    "detail": "Có trong SAMPLE nhưng không tìm thấy nhãn tương ứng trên UPLOAD.",
                }
            )
        for key in sorted(upload_keys - sample_keys):
            structure_issues.append(
                {
                    "field": upload_map[key]["label"],
                    "detail": "Xuất hiện trên UPLOAD nhưng không có trong SAMPLE.",
                }
            )

    missing_fields: list[dict[str, str]] = []
    for key in sorted(overlap):
        upload_value = upload_map[key]["value"]
        if _looks_like_placeholder(upload_value):
            missing_fields.append(
                {
                    "field": sample_map[key]["label"],
                    "detail": "Chưa được điền hoặc chỉ có ký tự placeholder.",
                }
            )

    return {
        "sample_fields": [sample_map[key]["label"] for key in sample_map],
        "upload_fields": [upload_map[key]["label"] for key in upload_map],
        "structure_match": structure_match,
        "structure_issues": structure_issues,
        "missing_fields": missing_fields,
        "status": "THIEU_THONG_TIN" if missing_fields else "DAY_DU",
        "accepted": structure_match == "KHOP_HOAN_TOAN" and not missing_fields,
    }


def _signature_label_from_text(text: str) -> str:
    lowered = _slugify_label(text)
    if "phu huynh" in lowered:
        return "Chu ky phu huynh"
    if "xac nhan" in lowered:
        return "Chu ky xac nhan"
    return "Chu ky nguoi lam don"


def _crop_signature_region(page_img: np.ndarray, bbox: dict[str, float]) -> np.ndarray:
    h, w = page_img.shape[:2]
    anchor_x0 = int(bbox["x0"] * w)
    anchor_x1 = int(bbox["x1"] * w)
    anchor_y0 = int(bbox["y0"] * h)
    anchor_y1 = int(bbox["y1"] * h)
    anchor_w = max(12, anchor_x1 - anchor_x0)
    anchor_h = max(12, anchor_y1 - anchor_y0)
    x0 = max(0, min(w - 1, anchor_x0 - anchor_w // 2))
    x1 = max(x0 + 1, min(w, anchor_x1 + anchor_w // 2))
    vertical_margin = max(anchor_h * 4, int(h * 0.08))
    y0 = max(0, min(h - 1, anchor_y0 - vertical_margin))
    y1 = max(y0 + 1, min(h, anchor_y1 + vertical_margin))
    return page_img[y0:y1, x0:x1]


def _ink_ratio(img: np.ndarray) -> float:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray < 220))


def _has_visible_signature_mark(upload_crop: np.ndarray, sample_crop: np.ndarray, upload_text: str, sample_text: str) -> bool:
    upload_ratio = _ink_ratio(upload_crop)
    sample_ratio = _ink_ratio(sample_crop)
    extra_text = upload_text.replace(sample_text, "", 1).strip()
    extra_slug = _slugify_label(extra_text)
    label_like_tokens = {
        "nguoi lam don",
        "phu huynh",
        "y kien cua phu huynh",
        "xac nhan",
        "co quan cong tac cua bo me",
    }
    has_text_beyond_label = bool(
        extra_text
        and (bool(_LETTER_RE.search(extra_text) or re.search(r"\d", extra_text)))
        and extra_slug not in label_like_tokens
    )
    return has_text_beyond_label or (upload_ratio > sample_ratio + 0.015 and upload_ratio > sample_ratio * 1.15)


def _derive_signature_checks(
    upload_pages: list[np.ndarray],
    sample_pages: list[np.ndarray],
    upload_signature_layout: list[dict] | None,
    sample_signature_layout: list[dict] | None,
) -> list[dict[str, str]]:
    if not upload_signature_layout or not sample_signature_layout:
        return []

    checks: list[dict[str, str]] = []
    page_count = min(
        len(upload_pages),
        len(sample_pages),
        len(upload_signature_layout),
        len(sample_signature_layout),
    )
    for page_index in range(page_count):
        sample_anchors = sample_signature_layout[page_index].get("anchors", [])
        upload_anchors = upload_signature_layout[page_index].get("anchors", [])
        if not sample_anchors:
            continue

        for sample_anchor in sample_anchors:
            label = _signature_label_from_text(sample_anchor["text"])
            upload_anchor = next(
                (
                    anchor
                    for anchor in upload_anchors
                    if anchor.get("label", _signature_label_from_text(anchor["text"])) == label
                ),
                sample_anchor,
            )
            label = sample_anchor.get("label", label)
            upload_crop = _crop_signature_region(upload_pages[page_index], upload_anchor["bbox"])
            sample_crop = _crop_signature_region(sample_pages[page_index], sample_anchor["bbox"])
            if _has_visible_signature_mark(
                upload_crop,
                sample_crop,
                upload_anchor.get("text", ""),
                sample_anchor.get("text", ""),
            ):
                checks.append(
                    {
                        "field": label,
                        "detail": "Đã có dấu hiệu đã ký.",
                    }
                )
            else:
                checks.append(
                    {
                        "field": label,
                        "detail": _MISSING_SIGNATURE_DETAIL,
                    }
                )

    deduped: dict[str, dict[str, str]] = {}
    for item in checks:
        deduped[item["field"]] = item
    return list(deduped.values())


def _filter_to_allowed_fields(
    items: list[dict[str, str]],
    allowed_keys: set[str] | None,
) -> list[dict[str, str]]:
    if not allowed_keys:
        return items
    filtered = []
    for item in items:
        if _slugify_label(item["field"]) in allowed_keys:
            filtered.append(item)
    return filtered


def _merge_model_with_text_precheck(payload: dict[str, Any], precheck: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(payload)
    merged["structure_issues"] = _normalize_items(merged.get("structure_issues"))
    merged["missing_fields"] = _normalize_items(merged.get("missing_fields"))
    merged["accepted"] = bool(merged.get("accepted", False))

    if precheck is None:
        return merged

    sample_field_keys = {_slugify_label(label) for label in precheck["sample_fields"]}
    derived_missing_map = {
        _slugify_label(item["field"]): item for item in precheck["missing_fields"]
    }
    model_missing = _filter_to_allowed_fields(merged["missing_fields"], sample_field_keys)
    for item in model_missing:
        derived_missing_map.setdefault(_slugify_label(item["field"]), item)

    if precheck["structure_match"] == "KHOP_HOAN_TOAN":
        merged["structure_match"] = "KHOP_HOAN_TOAN"
        merged["structure_issues"] = []
    else:
        merged["structure_match"] = precheck["structure_match"]
        merged["structure_issues"] = precheck["structure_issues"]

    merged["missing_fields"] = list(derived_missing_map.values())
    merged["status"] = "THIEU_THONG_TIN" if merged["missing_fields"] else "DAY_DU"
    merged["accepted"] = precheck["structure_match"] == "KHOP_HOAN_TOAN" and not merged["missing_fields"]

    if merged["missing_fields"] and int(merged.get("completeness_percent", 100)) == 100:
        merged["completeness_percent"] = max(0, 100 - len(merged["missing_fields"]) * 10)

    summary = str(merged.get("summary", "")).strip()
    if precheck["structure_match"] == "KHOP_HOAN_TOAN" and merged["missing_fields"]:
        merged["summary"] = (
            summary
            or "Tài liệu đúng mẫu biểu, nhưng còn thiếu một số trường thông tin cần điền."
        )
    return merged


def _build_precheck_message(precheck: dict[str, Any] | None) -> str | None:
    if precheck is None:
        return None
    lines = [
        "Tiền kiểm tra từ text layer PDF:",
        f"- structure_match_gợi_ý: {precheck['structure_match']}",
        f"- accepted_gợi_ý: {str(precheck['accepted']).lower()}",
        "- sample_fields:",
    ]
    lines.extend(f"  - {label}" for label in precheck["sample_fields"])
    if precheck["missing_fields"]:
        lines.append("- missing_fields_gợi_ý:")
        lines.extend(f"  - {item['field']}" for item in precheck["missing_fields"])
    else:
        lines.append("- missing_fields_gợi_ý: không có")
    lines.append(
        "Nếu kết quả vision mâu thuẫn với tiền kiểm tra text thì ưu tiên tiền kiểm tra text cho việc"
        " xác định structure_match và missing_fields."
    )
    return "\n".join(lines)


def _text_precheck_fallback_payload(precheck: dict[str, Any]) -> dict[str, Any]:
    missing_fields = list(precheck["missing_fields"])
    return {
        "confidence_percent": 70,
        "completeness_percent": min(85, max(0, 100 - len(missing_fields) * 10)),
        "structure_match": precheck["structure_match"],
        "status": "THIEU_THONG_TIN",
        "accepted": False,
        "structure_issues": list(precheck["structure_issues"]),
        "missing_fields": missing_fields,
        "summary": "OpenAI vision tạm thời không khả dụng; kết quả dựa trên text layer PDF.",
    }


def _apply_signature_checks(payload: dict[str, Any], signature_checks: list[dict[str, str]]) -> dict[str, Any]:
    merged = dict(payload)
    merged["signature_checks"] = signature_checks
    has_missing_signature = any(
        item["detail"] == _MISSING_SIGNATURE_DETAIL
        for item in signature_checks
    )
    if has_missing_signature:
        merged["accepted"] = False
        merged["status"] = "THIEU_THONG_TIN"
        if int(merged.get("completeness_percent", 100)) > 85:
            merged["completeness_percent"] = 85
        summary = str(merged.get("summary", "")).strip()
        if summary:
            merged["summary"] = summary + " Ho so con thieu chu ky bat buoc."
        else:
            merged["summary"] = "Ho so con thieu chu ky bat buoc."
    return merged


def _format_result(payload: dict[str, Any]) -> str:
    confidence = int(payload.get("confidence_percent", 0))
    completeness = int(payload.get("completeness_percent", 0))
    structure_match = str(payload.get("structure_match", "LECH_MOT_PHAN")).upper()
    status = str(payload.get("status", "THIEU_THONG_TIN")).upper()
    summary = str(payload.get("summary", "")).strip()
    structure_issues = _normalize_items(payload.get("structure_issues"))
    missing_fields = _normalize_items(payload.get("missing_fields"))
    signature_checks = _normalize_items(payload.get("signature_checks"))

    structure_label = structure_match.replace("_", " ")
    status_label = "DAY DU" if status == "DAY_DU" else "THIEU THONG TIN"

    parts = [
        f"**Độ tin cậy:** {confidence}%",
        "",
        f"**Mức độ đầy đủ:** {completeness}%",
        "",
        f"**Cấu trúc khớp:** {structure_label}",
        "",
        f"**Trạng thái:** {status_label}",
        "",
        "**Phần lệch cấu trúc:**",
    ]

    if structure_issues:
        parts.extend(f"- {item['field']}: {item['detail']}" for item in structure_issues)
    else:
        parts.append("- Không có")

    parts.extend(["", "**Trường chưa điền:**"])
    if missing_fields:
        parts.extend(f"- {item['field']}: {item['detail']}" for item in missing_fields)
    else:
        parts.append("- Không có")

    parts.extend(["", "**Kiểm tra chữ ký:**"])
    if signature_checks:
        parts.extend(f"- {item['field']}: {item['detail']}" for item in signature_checks)
    else:
        parts.append("- Không có")

    parts.extend(["", f"**Nhận xét:** {summary or 'Không có nhận xét'}"])
    return "\n".join(parts)


def verify_file(
    upload_pages: list[np.ndarray],
    sample_pages: list[np.ndarray],
    *,
    upload_text: str | None = None,
    sample_text: str | None = None,
    upload_signature_layout: list[dict] | None = None,
    sample_signature_layout: list[dict] | None = None,
) -> dict[str, Any]:
    client = _get_client()
    precheck = _derive_text_precheck(upload_text, sample_text)
    signature_checks = _derive_signature_checks(
        upload_pages,
        sample_pages,
        upload_signature_layout,
        sample_signature_layout,
    )

    content: list[dict[str, Any]] = [{"type": "text", "text": USER_PROMPT}]
    precheck_message = _build_precheck_message(precheck)
    if precheck_message:
        content.append({"type": "text", "text": precheck_message})
    if upload_text:
        content.append({"type": "text", "text": f"UPLOAD text trich xuat:\n{upload_text[:12000]}"})
    if sample_text:
        content.append({"type": "text", "text": f"SAMPLE text trich xuat:\n{sample_text[:12000]}"})

    _append_labeled_pages(content, "UPLOAD", upload_pages)
    _append_labeled_pages(content, "SAMPLE", sample_pages)

    try:
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
        )
    except (AuthenticationError, BadRequestError, NotFoundError, PermissionDeniedError, UnprocessableEntityError) as exc:
        raise PermanentVisionVerifyError(
            f"OpenAI vision request rejected: {type(exc).__name__}",
            error_code="openai_rejected",
        ) from exc
    except (APIConnectionError, APITimeoutError, InternalServerError, RateLimitError, httpx.TimeoutException, httpx.TransportError) as exc:
        if precheck is not None:
            return _text_precheck_fallback_payload(precheck)
        raise RetryableVisionVerifyError(
            f"OpenAI vision request failed: {type(exc).__name__}",
            error_code="openai_transient_failure",
        ) from exc
    try:
        message = response.choices[0].message.content or "{}"
        payload = _extract_json(message)
    except (AttributeError, IndexError, json.JSONDecodeError, TypeError) as exc:
        raise RetryableVisionVerifyError(
            "Invalid OpenAI vision response",
            error_code="invalid_openai_response",
        ) from exc
    merged = _merge_model_with_text_precheck(payload, precheck)
    return _apply_signature_checks(merged, signature_checks)


def run(
    upload_pages: list[np.ndarray],
    sample_pages: list[np.ndarray],
    *,
    upload_text: str | None = None,
    sample_text: str | None = None,
    upload_signature_layout: list[dict] | None = None,
    sample_signature_layout: list[dict] | None = None,
) -> dict[str, Any]:
    """
    Entry point for direct image/PDF verification.
    """
    if not upload_pages:
        raise PermanentVisionVerifyError(
            "Tai lieu upload rong, khong the kiem tra",
            error_code="empty_upload_pages",
        )
    if not sample_pages:
        raise PermanentVisionVerifyError(
            "Tai lieu mau rong, khong the kiem tra",
            error_code="empty_sample_pages",
        )

    print(f"  [LLM] Upload pages : {len(upload_pages)}")
    print(f"  [LLM] Sample pages : {len(sample_pages)}")
    if upload_text and sample_text:
        print("  [LLM] Có text layer PDF, sẽ dùng thêm text precheck để giảm hallucination.")
    print(f"  [LLM] Gọi OpenAI ({OPENAI_MODEL}) để đối chiếu trực tiếp 2 bộ tài liệu...")

    payload = verify_file(
        upload_pages,
        sample_pages,
        upload_text=upload_text,
        sample_text=sample_text,
        upload_signature_layout=upload_signature_layout,
        sample_signature_layout=sample_signature_layout,
    )
    accepted = bool(payload.get("accepted", False))

    print(f"  [LLM] Kết quả: {'TIẾP NHẬN' if accepted else 'TỪ CHỐI'}")

    return {
        "result": _format_result(payload),
        "accepted": accepted,
        "OCR_upload_confidence": -1.0,
        "OCR_sample_confidence": -1.0,
    }


if __name__ == "__main__":
    import importlib
    import fitz

    _STAGES_DIR = os.path.dirname(__file__)
    if _STAGES_DIR not in sys.path:
        sys.path.insert(0, _STAGES_DIR)

    preprocess = importlib.import_module("preprocess")

    def _pdf_text(path: str) -> str | None:
        if not path.lower().endswith(".pdf"):
            return None
        doc = fitz.open(path)
        try:
            return "\n".join(page.get_text("text") for page in doc).strip() or None
        finally:
            doc.close()

    _BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
    _INPUT_DIR = os.path.join(_BASE_DIR, "data", "input")
    _inputs = sorted(
        f for f in os.listdir(_INPUT_DIR) if f.lower().endswith((".jpg", ".jpeg", ".png", ".pdf"))
    )

    if len(_inputs) < 2 and len(sys.argv) < 3:
        print("Can 2 file de test: upload va sample")
        sys.exit(1)

    upload_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(_INPUT_DIR, _inputs[0])
    sample_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(_INPUT_DIR, _inputs[1])

    print("== LLM Verify File ==")
    print(f"  upload: {upload_path}")
    print(f"  sample: {sample_path}\n")

    upload_pages = preprocess.run(upload_path)
    sample_pages = preprocess.run(sample_path)
    out = run(
        upload_pages,
        sample_pages,
        upload_text=_pdf_text(upload_path),
        sample_text=_pdf_text(sample_path),
    )

    print("\n== Ket qua cuoi ==")
    print(out["result"])

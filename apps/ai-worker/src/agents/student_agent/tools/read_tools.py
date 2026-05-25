"""Read-only LangChain tools for the Student chatbot (Phase 2).

All queries are hardcoded parameterized SQL — no SQLDatabaseToolkit is used.
Each tool:
- Uses ``get_pipeline_engine()`` for async DB access (read-only pool).
- Returns a Vietnamese-formatted human-readable string for the LLM.
- Handles all DB errors gracefully — returns an error string, never raises.

All document-scoped queries double-guard on ``student_id = :user_id`` so a
student can never see another student's documents even if the agent is tricked
into passing an arbitrary ``document_id``.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from langchain_core.tools import tool
from sqlalchemy import bindparam, text

from src.core.cache import cache_get_json, cache_get_text, cache_set_json, cache_set_text
from src.core.config import get_settings
from src.core.db import get_pipeline_engine

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_STATUS_VI = {
    "DRAFT": "Bản nháp",
    "SUBMITTED": "Đã tiếp nhận",
    "PENDING_AI": "Đang phân tích hồ sơ",
    "PENDING_REVIEW_MANUAL": "Đang chờ xử lý thủ công",
    "PROCESSING": "Đang xử lý",
    "NEEDS_UPDATE": "Cần bổ sung",
    "REJECTED": "Bị từ chối",
    "APPROVED_FINAL": "Hoàn thành",
    "INVALID_IMAGE_REJECTED": "Ảnh không hợp lệ",
    "draft": "Bản nháp",
    "submitted": "Đã nộp",
    "under_review": "Đang xét duyệt",
    "approved": "Đã duyệt",
    "rejected": "Bị từ chối",
    "returned": "Bị trả lại",
    "cancelled": "Đã huỷ",
}

_MAX_LIST_LIMIT = 100
_MAX_PROCESS_QUERY_CHARS = 200
_MAX_PROCESS_QUERY_TERMS = 8
_MARKDOWN_ESCAPE_RE = re.compile(r"([\\`*_{}\[\]()#+\-.!|>])")


def _markdown_text(value: Any) -> str:
    text_value = "N/A" if value is None else str(value)
    normalized_text = " ".join(text_value.split())
    return _MARKDOWN_ESCAPE_RE.sub(r"\\\1", normalized_text)


def _document_types_cache_key(limit: int) -> str:
    return f"chatbot:student:v1:document_types:{limit}"


def _cache_component(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def _doc_type_process_cache_key(doc_type_id: str) -> str:
    return f"chatbot:common:v1:doc_type_process:{_cache_component(doc_type_id)}"


def _departments_cache_key(dept_ids: list[str]) -> str:
    digest = hashlib.sha256("\x1f".join(dept_ids).encode("utf-8")).hexdigest()
    return f"chatbot:common:v1:departments:{digest}"


_PROCESS_QUERY_STOPWORDS = {
    "quy",
    "trình",
    "quy trình",
    "xử",
    "lý",
    "xử lý",
    "đơn",
    "hồ",
    "sơ",
    "hồ sơ",
    "loại",
    "của",
    "cho",
    "về",
    "như",
    "thế",
    "nào",
    "ra",
    "sao",
    "process",
    "workflow",
}


def _vi_status(status: str | None, current_dept_name: str | None = None) -> str:
    if status is None:
        return "Không xác định"

    normalized_status = status.upper()
    if normalized_status == "APPROVED_FINAL":
        return "Hoàn thành"
    if normalized_status.startswith("ROUTED_STEP_"):
        return f"{current_dept_name} đang xử lý" if current_dept_name else "Đang xử lý"

    return _STATUS_VI.get(normalized_status, _STATUS_VI.get(status.lower(), status))


def _fmt_dt(value: Any) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return value
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.strftime("%d/%m/%Y %H:%M")
    return str(value)


def _rows_from_result(result: Any) -> list[dict]:
    return [dict(r) for r in result.mappings().all()]


def _clamp_limit(limit: int) -> int:
    try:
        value = int(limit)
    except (TypeError, ValueError):
        value = 20
    return max(1, min(value, _MAX_LIST_LIMIT))


def _query_terms(query: str) -> list[str]:
    trimmed_query = query.strip()[:_MAX_PROCESS_QUERY_CHARS]
    words = [word for word in re.split(r"\W+", trimmed_query.lower()) if len(word) >= 2]
    terms = [trimmed_query]
    terms.extend(word for word in words if word not in _PROCESS_QUERY_STOPWORDS)
    return list(dict.fromkeys(term for term in terms if term))[:_MAX_PROCESS_QUERY_TERMS]


def _normalize_workflow_steps(raw_steps: Any) -> list[Any]:
    if not raw_steps:
        return []
    if isinstance(raw_steps, str):
        try:
            parsed = json.loads(raw_steps)
        except (ValueError, TypeError):
            return []
        return parsed if isinstance(parsed, list) else []
    return raw_steps if isinstance(raw_steps, list) else []


def _extract_workflow_dept_ids(steps: list[Any]) -> list[str]:
    return list(
        dict.fromkeys(
            str(dept_id)
            for step in steps
            if isinstance(step, dict)
            for dept_id in [step.get("dept_id") or step.get("department_id")]
            if dept_id
        )
    )


def _summarize_form_data(value: Any) -> str:
    if isinstance(value, dict):
        field_count = len(value)
    elif isinstance(value, list):
        field_count = len(value)
    else:
        return ""
    if field_count <= 0:
        return ""
    return f"đã nộp {field_count} trường thông tin"


def _format_document_type_process(
    row: dict[str, Any], departments_by_id: dict[str, str] | None = None
) -> str:
    steps = _normalize_workflow_steps(row.get("workflow_steps"))
    department_lookup = departments_by_id or {}

    lines = [
        f"Loại hồ sơ phù hợp: {row['name']}",
        f"Mã loại hồ sơ: {row.get('id', 'N/A')}",
        f"Quy trình xét duyệt: {row['name']}",
        f"  Tổng SLA: {row.get('sla_hours', '?')} giờ",
    ]

    if not steps:
        lines.append("  (Chưa có bước xét duyệt được cấu hình.)")
        return "\n".join(lines)

    lines.append(f"\nGồm {len(steps)} bước:")
    for idx, step in enumerate(steps, start=1):
        if isinstance(step, dict):
            name = step.get("name") or step.get("step_name") or f"Bước {idx}"
            role = step.get("role") or step.get("approver_role") or "N/A"
            sla = step.get("sla_hours")
            sla_str = f" | SLA {sla}h" if sla is not None else ""
            desc = step.get("description") or ""
            desc_str = f"\n      {desc}" if desc else ""
            dept_id = step.get("dept_id") or step.get("department_id")
            dept_name = (
                department_lookup.get(str(dept_id))
                if dept_id is not None
                else None
            )
            responsible_department = dept_name or "Chưa xác định"
            lines.append(
                f"  {idx}. {name} | Phòng/Khoa phụ trách: {responsible_department} "
                f"| Vai trò xét duyệt: {role}{sla_str}{desc_str}"
            )
        else:
            lines.append(
                f"  {idx}. Bước {idx} | Phòng/Khoa phụ trách: Chưa xác định "
                "| Vai trò xét duyệt: N/A"
            )

    return "\n".join(lines)


async def _fetch_departments_by_ids(dept_ids: list[str]) -> dict[str, str]:
    normalized_dept_ids = sorted(dict.fromkeys(str(dept_id) for dept_id in dept_ids if dept_id))
    if not normalized_dept_ids:
        return {}

    cache_key = _departments_cache_key(normalized_dept_ids)
    cached = await cache_get_json(cache_key)
    if isinstance(cached, dict):
        return {str(key): str(value) for key, value in cached.items()}

    sql = text(
        """
        SELECT id::text AS id, name
        FROM departments
        WHERE id::text IN :dept_ids
        """
    ).bindparams(bindparam("dept_ids", expanding=True))

    engine = get_pipeline_engine()
    async with engine.connect() as conn:
        result = await conn.execute(sql, {"dept_ids": normalized_dept_ids})
        rows = _rows_from_result(result)

    departments_by_id = {
        str(row.get("id")): str(row.get("name"))
        for row in rows
        if row.get("id") and row.get("name")
    }
    await cache_set_json(
        cache_key,
        departments_by_id,
        get_settings().chatbot_department_cache_ttl_seconds,
    )
    return departments_by_id


# ---------------------------------------------------------------------------
# Tool: get_my_documents
# ---------------------------------------------------------------------------

@tool
async def get_my_documents(
    user_id: str,
    status: str | None = None,
    limit: int = 20,
) -> str:
    """Lấy danh sách hồ sơ của sinh viên hiện tại.

    Args:
        user_id: UUID của sinh viên, do hệ thống cung cấp.
        status: Lọc theo trạng thái, vd: 'SUBMITTED', 'APPROVED', 'REJECTED'.
            Để trống nếu muốn lấy tất cả.
        limit: Số lượng tối đa trả về (mặc định 20).
    """
    safe_limit = _clamp_limit(limit)
    status_normalized = str(status).strip().upper() if status is not None else None
    status_filter = "AND d.status = :status" if status_normalized else ""
    sql = text(
        f"""
        SELECT d.id, d.file_name, d.status, d.submission_type, d.created_at,
               dt.name AS doc_type_name, dept.name AS current_dept_name
        FROM documents d
        JOIN document_types dt ON dt.id = d.doc_type_id
        LEFT JOIN departments dept ON dept.id = d.current_dept_id
        WHERE d.student_id = :user_id
          {status_filter}
        ORDER BY d.created_at DESC
        LIMIT :limit
        """
    )
    params: dict[str, Any] = {"user_id": user_id, "limit": safe_limit}
    if status_normalized:
        params["status"] = status_normalized

    try:
        engine = get_pipeline_engine()
        async with engine.connect() as conn:
            result = await conn.execute(sql, params)
            rows = _rows_from_result(result)
    except Exception:  # noqa: BLE001
        logger.exception("get_my_documents failed")
        return "Hiện không thể truy vấn danh sách hồ sơ. Vui lòng thử lại sau."

    if not rows:
        if status_normalized:
            return f"Bạn chưa có hồ sơ nào với trạng thái '{_vi_status(status_normalized)}'."
        return "Bạn chưa nộp hồ sơ nào."

    lines = [
        f"Danh sách hồ sơ của bạn ({len(rows)} hồ sơ):",
        "",
        "| Hồ sơ | Mã hồ sơ | Loại | Hình thức | Trạng thái | Ngày tạo |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        name = r.get("file_name") or r.get("doc_type_name") or "Hồ sơ không tên"
        lines.append(
            f"| {_markdown_text(name)} "
            f"| {_markdown_text(r['id'])} "
            f"| {_markdown_text(r.get('doc_type_name'))} "
            f"| {_markdown_text(r.get('submission_type'))} "
            f"| {_markdown_text(_vi_status(r['status'], r.get('current_dept_name')))} "
            f"| {_markdown_text(_fmt_dt(r.get('created_at')))} |"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: get_my_document_detail
# ---------------------------------------------------------------------------

@tool
async def get_my_document_detail(user_id: str, document_id: str) -> str:
    """Lấy chi tiết một hồ sơ cụ thể của sinh viên kèm lịch sử xét duyệt.

    Truy vấn được giới hạn kép: vừa theo document_id vừa theo student_id,
    nên sinh viên không thể xem hồ sơ của người khác.

    Args:
        user_id: UUID của sinh viên, do hệ thống cung cấp.
        document_id: Mã hồ sơ cần xem chi tiết.
    """
    doc_sql = text(
        """
        SELECT d.id, d.status, d.current_dept_id, d.doc_type_id,
               d.student_id, d.submission_type, d.file_name,
               d.file_url IS NOT NULL AS has_attachment,
               d.form_data, d.created_at, d.updated_at,
               dt.name AS doc_type_name, dt.sla_hours,
               dept.name AS current_dept_name
        FROM documents d
        JOIN document_types dt ON dt.id = d.doc_type_id
        LEFT JOIN departments dept ON dept.id = d.current_dept_id
        WHERE d.id = :document_id
          AND d.student_id = :user_id
        """
    )
    approval_sql = text(
        """
        SELECT a.id, a.action, a.step_index,
               a.previous_status, a.new_status, a.created_at
        FROM approvals a
        WHERE a.document_id = :document_id
        ORDER BY a.step_index ASC, a.created_at ASC
        """
    )
    try:
        engine = get_pipeline_engine()
        async with engine.connect() as conn:
            doc_result = await conn.execute(
                doc_sql, {"document_id": document_id, "user_id": user_id}
            )
            doc_rows = _rows_from_result(doc_result)
            if not doc_rows:
                return (
                    f"Không tìm thấy hồ sơ có mã {document_id} "
                    f"thuộc về bạn."
                )
            approval_result = await conn.execute(
                approval_sql, {"document_id": document_id}
            )
            approval_rows = _rows_from_result(approval_result)
    except Exception:  # noqa: BLE001
        logger.exception("get_my_document_detail failed")
        return "Hiện không thể truy vấn chi tiết hồ sơ. Vui lòng thử lại sau."

    doc = doc_rows[0]
    name = doc.get("file_name") or doc.get("doc_type_name") or "Hồ sơ không tên"
    lines = [
        f"Chi tiết hồ sơ [Mã {doc['id']}]: {name}",
        f"  Loại hồ sơ : {doc.get('doc_type_name', 'N/A')} "
        f"(SLA {doc.get('sla_hours', '?')} giờ)",
        f"  Trạng thái : {_vi_status(doc['status'], doc.get('current_dept_name'))}",
        f"  Hình thức  : {doc.get('submission_type', 'N/A')}",
        f"  Ngày tạo   : {_fmt_dt(doc.get('created_at'))}",
        f"  Cập nhật   : {_fmt_dt(doc.get('updated_at'))}",
    ]
    if doc.get("has_attachment"):
        attachment_name = str(doc.get("file_name") or "").strip()
        attachment_text = f"Có ({attachment_name})" if attachment_name else "Có"
        lines.append(f"  Tệp đính kèm: {attachment_text}")
    form_summary = _summarize_form_data(doc.get("form_data"))
    if form_summary:
        lines.append(f"  Dữ liệu biểu mẫu: {form_summary}")

    if approval_rows:
        lines.append(f"\nLịch sử xét duyệt ({len(approval_rows)} bước):")
        for ap in approval_rows:
            lines.append(
                f"  Bước {ap.get('step_index', '?')} | {ap['action']} "
                f"[{_vi_status(ap.get('previous_status'))} → "
                f"{_vi_status(ap.get('new_status'))}] "
                f"| {_fmt_dt(ap.get('created_at'))}"
            )
    else:
        lines.append("\nChưa có hoạt động xét duyệt nào.")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: get_document_types
# ---------------------------------------------------------------------------

@tool
async def get_document_types(limit: int = 20) -> str:
    """Liệt kê các loại hồ sơ đang được phép nộp trong hệ thống.

    Args:
        limit: Số lượng tối đa (mặc định 20).
    """
    safe_limit = _clamp_limit(limit)
    cache_key = _document_types_cache_key(safe_limit)
    cached = await cache_get_text(cache_key)
    if cached is not None:
        return cached

    sql = text(
        """
        SELECT id, name, sla_hours, form_schema
        FROM document_types
        WHERE is_active = true
        ORDER BY name ASC
        LIMIT :limit
        """
    )
    try:
        engine = get_pipeline_engine()
        async with engine.connect() as conn:
            result = await conn.execute(sql, {"limit": safe_limit})
            rows = _rows_from_result(result)
    except Exception:  # noqa: BLE001
        logger.exception("get_document_types failed")
        return "Hiện không thể truy vấn danh sách loại hồ sơ. Vui lòng thử lại sau."

    if not rows:
        result_text = "Hiện chưa có loại hồ sơ nào được mở."
        await cache_set_text(
            cache_key,
            result_text,
            get_settings().chatbot_metadata_cache_ttl_seconds,
        )
        return result_text

    lines = [f"Các loại hồ sơ đang mở ({len(rows)} loại):"]
    for r in rows:
        schema = r.get("form_schema") or {}
        if isinstance(schema, str):
            try:
                schema = json.loads(schema)
            except (ValueError, TypeError):
                schema = {}
        n_fields = len(schema.get("fields", []) if isinstance(schema, dict) else [])
        lines.append(
            f"  [Mã loại {r['id']}] {r['name']} "
            f"| SLA: {r.get('sla_hours', '?')} giờ "
            f"| Số trường biểu mẫu: {n_fields}"
        )
    result_text = "\n".join(lines)
    await cache_set_text(
        cache_key,
        result_text,
        get_settings().chatbot_metadata_cache_ttl_seconds,
    )
    return result_text


# ---------------------------------------------------------------------------
# Tool: get_document_type_process
# ---------------------------------------------------------------------------

@tool
async def get_document_type_process(doc_type_id: str) -> str:
    """Mô tả quy trình xét duyệt của một loại hồ sơ.

    Args:
        doc_type_id: Mã loại hồ sơ (xem từ get_document_types).
    """
    cache_key = _doc_type_process_cache_key(doc_type_id)
    cached = await cache_get_text(cache_key)
    if cached is not None:
        return cached

    sql = text(
        """
        SELECT id, name, workflow_steps, sla_hours
        FROM document_types
        WHERE id = :doc_type_id
        """
    )
    try:
        engine = get_pipeline_engine()
        async with engine.connect() as conn:
            result = await conn.execute(sql, {"doc_type_id": doc_type_id})
            rows = _rows_from_result(result)

        if not rows:
            return f"Không tìm thấy loại hồ sơ có mã '{doc_type_id}'."

        steps = _normalize_workflow_steps(rows[0].get("workflow_steps"))
        dept_ids = _extract_workflow_dept_ids(steps)
        departments_by_id: dict[str, str] = {}
        if dept_ids:
            try:
                departments_by_id = await _fetch_departments_by_ids(dept_ids)
            except Exception:  # noqa: BLE001
                logger.exception("department lookup failed in get_document_type_process")
        result_text = _format_document_type_process(rows[0], departments_by_id)
        await cache_set_text(
            cache_key,
            result_text,
            get_settings().chatbot_metadata_cache_ttl_seconds,
        )
        return result_text
    except Exception:  # noqa: BLE001
        logger.exception("get_document_type_process failed")
        return "Hiện không thể truy vấn quy trình hồ sơ. Vui lòng thử lại sau."


@tool
async def get_document_type_process_by_name(query: str) -> str:
    """Tìm loại hồ sơ theo tên gần đúng và mô tả quy trình xét duyệt.

    Args:
        query: Tên hoặc cụm từ mô tả loại đơn, ví dụ 'khiếu nại điểm thi'.
    """
    terms = _query_terms(query)
    if not terms:
        return "Vui lòng cho biết tên hoặc nội dung loại hồ sơ cần xem quy trình."

    conditions = " OR ".join(
        f"lower(name) LIKE lower(:pattern_{idx}) "
        f"OR lower(coalesce(description, '')) LIKE lower(:pattern_{idx})"
        for idx, _ in enumerate(terms)
    )
    sql = text(
        f"""
        SELECT id, name, workflow_steps, sla_hours
        FROM document_types
        WHERE is_active = true
          AND ({conditions})
        ORDER BY name ASC
        LIMIT 5
        """
    )
    params = {f"pattern_{idx}": f"%{term}%" for idx, term in enumerate(terms)}
    try:
        engine = get_pipeline_engine()
        async with engine.connect() as conn:
            result = await conn.execute(sql, params)
            rows = _rows_from_result(result)

        if not rows:
            return (
                f"Không tìm thấy loại hồ sơ phù hợp với '{query}'. "
                "Bạn có thể dùng get_document_types để xem các loại hồ sơ đang mở."
            )

        first_row = rows[0]
        steps = _normalize_workflow_steps(first_row.get("workflow_steps"))
        dept_ids = _extract_workflow_dept_ids(steps)
        departments_by_id: dict[str, str] = {}
        if dept_ids:
            try:
                departments_by_id = await _fetch_departments_by_ids(dept_ids)
            except Exception:  # noqa: BLE001
                logger.exception("department lookup failed in get_document_type_process_by_name")
        formatted_first_row = _format_document_type_process(first_row, departments_by_id)

        if len(rows) > 1:
            names = ", ".join(f"{row['name']} (mã {row['id']})" for row in rows)
            return (
                "Tìm thấy nhiều loại hồ sơ phù hợp: "
                f"{names}. Dưới đây là quy trình của kết quả đầu tiên.\n\n"
                f"{formatted_first_row}"
            )

        return formatted_first_row
    except Exception:  # noqa: BLE001
        logger.exception("get_document_type_process_by_name failed")
        return "Hiện không thể tìm quy trình theo tên loại hồ sơ. Vui lòng thử lại sau."

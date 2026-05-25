"""Read-only LangChain tools for Admin/Staff/Approver chatbot (Phase 3).

Each tool:
- Uses ``get_pipeline_session_factory()`` for async DB access (read-only pool).
- Returns a human-readable string the LLM can reason over directly.
- Handles all DB errors gracefully — returns an error string, never raises.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Any

from langchain_core.tools import tool
from sqlalchemy import text

from src.core.cache import cache_get_json, cache_get_text, cache_set_json, cache_set_text
from src.core.config import get_settings
from src.core.db import get_pipeline_session_factory

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value


def _hours_remaining(created_at: Any, sla_hours: int) -> float:
    """Return hours left until SLA breach (negative = overdue)."""
    if created_at is None:
        return float("inf")
    created_at = _parse_datetime(created_at)
    elapsed = (_utcnow() - created_at).total_seconds() / 3600
    return sla_hours - elapsed


def _document_label(row: dict) -> str:
    return str(row.get("document_label") or row.get("title") or row.get("file_name") or "N/A")


ROUTED_STEP_STATUSES = tuple(f"ROUTED_STEP_{index}" for index in range(10))
ACTIVE_DOCUMENT_STATUSES = (
    "SUBMITTED",
    "PENDING_AI",
    "PROCESSING",
    "PENDING_REVIEW_MANUAL",
    *ROUTED_STEP_STATUSES,
)
_MAX_PROCESS_QUERY_CHARS = 200
_MAX_PROCESS_QUERY_TERMS = 8
_EXACT_PROCESS_MATCH_SCORE = 100
_NAME_PROCESS_MATCH_SCORE = 80
_DESCRIPTION_PROCESS_MATCH_SCORE = 60
_PROCESS_QUERY_STOPWORDS = {
    "quy",
    "trình",
    "trinh",
    "quy trình",
    "quy trinh",
    "xử",
    "xu",
    "lý",
    "ly",
    "xử lý",
    "xu ly",
    "đơn",
    "don",
    "hồ",
    "ho",
    "sơ",
    "so",
    "hồ sơ",
    "ho so",
    "loại",
    "của",
    "cho",
    "về",
    "như",
    "thế",
    "nào",
    "ra",
    "sao",
    "xin",
    "giấy",
    "giay",
    "mẫu",
    "mau",
    "cấp",
    "cap",
    "đăng",
    "dang",
    "ký",
    "ky",
    "đăng ký",
    "dang ky",
    "process",
    "workflow",
}

STATUS_LABELS = {
    "SUBMITTED": "Đã nộp",
    "PENDING_AI": "AI đang xử lý",
    "PROCESSING": "Đang xử lý",
    "PENDING_REVIEW_MANUAL": "Chờ duyệt thủ công",
    "NEEDS_UPDATE": "Cần bổ sung",
    "REJECTED": "Từ chối",
    "APPROVED_FINAL": "Đã duyệt hoàn tất",
    "INVALID_IMAGE_REJECTED": "Ảnh không hợp lệ",
}
VALID_DOCUMENT_STATUSES = (*STATUS_LABELS.keys(), *ROUTED_STEP_STATUSES)
DOCUMENT_STATUS_INPUTS = {
    **{status.lower(): status for status in VALID_DOCUMENT_STATUSES},
    **{label.lower(): status for status, label in STATUS_LABELS.items()},
}
GLOBAL_DEPT_INPUTS = {"", "*", "all", "tất cả", "tat ca", "toàn bộ", "toan bo"}


def _cache_component(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def _doc_type_process_cache_key(doc_type_id: str) -> str:
    return f"chatbot:common:v1:doc_type_process:{_cache_component(doc_type_id)}"


def _departments_cache_key(dept_ids: list[str]) -> str:
    digest = hashlib.sha256("\x1f".join(dept_ids).encode("utf-8")).hexdigest()
    return f"chatbot:common:v1:departments:{digest}"


def _document_created_at(row: dict) -> Any:
    return row.get("created_at") or row.get("submitted_at")


def _document_sla_deadline(row: dict) -> Any:
    return row.get("sla_deadline")


def _hours_until_deadline(deadline: Any) -> float:
    if deadline is None:
        return float("inf")
    deadline = _parse_datetime(deadline)
    return (deadline - _utcnow()).total_seconds() / 3600


def _sla_hours_remaining(row: dict) -> float:
    deadline = _document_sla_deadline(row)
    if deadline is not None:
        return _hours_until_deadline(deadline)
    return _hours_remaining(_document_created_at(row), row.get("sla_hours", 48))


def _status_label(status: Any) -> str:
    normalized = str(status or "N/A").upper()
    if normalized.startswith("ROUTED_STEP_"):
        try:
            step = int(normalized.removeprefix("ROUTED_STEP_")) + 1
        except ValueError:
            return "Đang xử lý theo quy trình"
        return f"Đang xử lý tại bước {step}"
    return STATUS_LABELS.get(normalized, str(status or "N/A"))


def _validated_dept_id(dept_id: str | None) -> str | None:
    if dept_id is None:
        return None
    stripped_dept_id = str(dept_id).strip()
    if stripped_dept_id.lower() in GLOBAL_DEPT_INPUTS:
        return None
    try:
        return str(uuid.UUID(stripped_dept_id))
    except ValueError:
        return ""


def _validated_status(status: str | None) -> str | None:
    if status is None:
        return None
    return DOCUMENT_STATUS_INPUTS.get(str(status).strip().lower(), "")


def _active_status_sql_literals() -> str:
    return ", ".join(f"'{status}'" for status in ACTIVE_DOCUMENT_STATUSES)


def _fmt_row(row: dict) -> str:
    """Format a single document row into a readable summary line."""
    hrs = _sla_hours_remaining(row)
    urgency = f"OVERDUE by {abs(hrs):.1f}h" if hrs < 0 else f"{hrs:.1f}h remaining"
    return (
        f"  [ID {row['id']}] {_document_label(row)} | status={_status_label(row.get('status'))} "
        f"| type={row.get('doc_type_name', 'N/A')} | SLA: {urgency}"
    )


def _rows_from_result(result: Any) -> list[dict]:
    return [dict(r) for r in result.mappings().all()]


def _tool_step_error(tool_name: str) -> str:
    return (
        "TOOL_STEP_FAILED\n"
        "recoverable: true\n"
        f"failed_tool: {tool_name}\n"
        "error_type: read_query_error\n"
        "error_summary: Read query failed safely.\n"
        "retry_instruction: Retry once with canonical schema or report that the data could not be retrieved safely."
    )


def _clamp_limit(limit: int, default: int = 20, maximum: int = 100) -> int:
    if not isinstance(limit, int) or limit < 1:
        return default
    return min(limit, maximum)


def _normalize_document_type_text(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value.lower())
    without_accents = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", without_accents.replace("đ", "d")).strip()


def _query_terms(query: str) -> list[str]:
    trimmed_query = query.strip()[:_MAX_PROCESS_QUERY_CHARS]
    normalized_query = _normalize_document_type_text(trimmed_query)
    words = [word for word in re.split(r"\W+", normalized_query) if len(word) >= 2]
    terms = [word for word in words if word not in _PROCESS_QUERY_STOPWORDS]
    return list(dict.fromkeys(term for term in terms if term))[:_MAX_PROCESS_QUERY_TERMS]


def _candidate_search_terms(query: str, significant_terms: list[str]) -> list[str]:
    trimmed_query = query.strip()[:_MAX_PROCESS_QUERY_CHARS]
    normalized_query = _normalize_document_type_text(trimmed_query)
    original_words = [
        word.lower()
        for word in re.split(r"\W+", trimmed_query)
        if len(word) >= 2 and _normalize_document_type_text(word) not in _PROCESS_QUERY_STOPWORDS
    ]
    return list(dict.fromkeys([trimmed_query, normalized_query, *original_words, *significant_terms]))[:_MAX_PROCESS_QUERY_TERMS]


def _document_type_match_score(query: str, significant_terms: list[str], row: dict[str, Any]) -> int:
    normalized_query = _normalize_document_type_text(query.strip()[:_MAX_PROCESS_QUERY_CHARS])
    normalized_name = _normalize_document_type_text(str(row.get("name") or ""))
    normalized_description = _normalize_document_type_text(str(row.get("description") or ""))
    normalized_searchable_text = f"{normalized_name} {normalized_description}".strip()

    if normalized_query and normalized_query == normalized_name:
        return _EXACT_PROCESS_MATCH_SCORE
    if normalized_query and normalized_query in normalized_name:
        return _EXACT_PROCESS_MATCH_SCORE - 5
    if len(significant_terms) < 2:
        return 0
    if significant_terms and all(term in normalized_name for term in significant_terms):
        return _NAME_PROCESS_MATCH_SCORE + len(significant_terms)
    if significant_terms and all(term in normalized_searchable_text for term in significant_terms):
        return _DESCRIPTION_PROCESS_MATCH_SCORE + len(significant_terms)
    return 0


def _rank_document_type_matches(query: str, significant_terms: list[str], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scored_rows = [
        (_document_type_match_score(query, significant_terms, row), index, row)
        for index, row in enumerate(rows)
    ]
    return [
        row
        for score, _index, row in sorted(scored_rows, key=lambda item: (-item[0], item[1]))
        if score > 0
    ]


def _normalize_workflow_steps(raw_steps: Any) -> list[Any]:
    if not raw_steps:
        return []
    if isinstance(raw_steps, str):
        try:
            parsed = json.loads(raw_steps)
        except (TypeError, ValueError):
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


def _format_document_type_process(
    row: dict[str, Any], departments_by_id: dict[str, str] | None = None
) -> str:
    steps = _normalize_workflow_steps(row.get("workflow_steps"))
    department_lookup = departments_by_id or {}
    lines = [
        f"Loại hồ sơ phù hợp: {row['name']}",
        f"Mã loại hồ sơ: {row.get('id', 'N/A')}",
        f"Quy trình xét duyệt: {row['name']}",
        f"  Tổng thời gian xử lý: {row.get('sla_hours', '?')} giờ",
    ]

    if not steps:
        lines.append("  (Chưa có bước xét duyệt được cấu hình.)")
        return "\n".join(lines)

    lines.append(f"\nGồm {len(steps)} bước:")
    for idx, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            lines.append(
                f"  {idx}. Bước {idx} | Phòng/Khoa phụ trách: Chưa xác định "
                "| Vai trò xét duyệt: N/A"
            )
            continue

        name = step.get("name") or step.get("step_name") or f"Bước {idx}"
        role = step.get("role") or step.get("approver_role") or "N/A"
        sla = step.get("sla_hours")
        sla_str = f" | SLA {sla}h" if sla is not None else ""
        desc = step.get("description") or ""
        desc_str = f"\n      {desc}" if desc else ""
        dept_id = step.get("dept_id") or step.get("department_id")
        dept_name = department_lookup.get(str(dept_id)) if dept_id is not None else None
        responsible_department = dept_name or "Chưa xác định"
        lines.append(
            f"  {idx}. {name} | Phòng/Khoa phụ trách: {responsible_department} "
            f"| Vai trò xét duyệt: {role}{sla_str}{desc_str}"
        )

    return "\n".join(lines)


async def _fetch_departments_by_ids(dept_ids: list[str]) -> dict[str, str]:
    normalized_dept_ids = sorted(dict.fromkeys(str(dept_id) for dept_id in dept_ids if dept_id))
    if not normalized_dept_ids:
        return {}

    cached = await cache_get_json(_departments_cache_key(normalized_dept_ids))
    if isinstance(cached, dict):
        return {str(key): str(value) for key, value in cached.items()}

    from sqlalchemy import bindparam

    sql = text(
        """
        SELECT id::text AS id, name
        FROM departments
        WHERE id::text IN :dept_ids
        """
    ).bindparams(bindparam("dept_ids", expanding=True))

    factory = get_pipeline_session_factory()
    async with factory() as session:
        result = await session.execute(sql, {"dept_ids": normalized_dept_ids})
        rows = _rows_from_result(result)

    departments_by_id = {
        str(row.get("id")): str(row.get("name"))
        for row in rows
        if row.get("id") and row.get("name")
    }
    await cache_set_json(
        _departments_cache_key(normalized_dept_ids),
        departments_by_id,
        get_settings().chatbot_department_cache_ttl_seconds,
    )
    return departments_by_id


# ---------------------------------------------------------------------------
# Tool: get_document_type_process
# ---------------------------------------------------------------------------

@tool
async def get_document_type_process(doc_type_id: str) -> str:
    """Mô tả quy trình xét duyệt của một loại hồ sơ theo mã loại hồ sơ.

    Args:
        doc_type_id: Mã loại hồ sơ trong bảng document_types.
    """
    cache_key = _doc_type_process_cache_key(doc_type_id)
    cached = await cache_get_text(cache_key)
    if cached is not None:
        return cached

    sql = text(
        """
        SELECT id, name, workflow_steps, sla_hours
        FROM document_types
        WHERE id::text = :doc_type_id
        LIMIT 1
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            result = await session.execute(sql, {"doc_type_id": doc_type_id})
            rows = _rows_from_result(result)

        if not rows:
            return f"Không tìm thấy loại hồ sơ có mã '{doc_type_id}'."

        steps = _normalize_workflow_steps(rows[0].get("workflow_steps"))
        departments_by_id = await _fetch_departments_by_ids(_extract_workflow_dept_ids(steps))
        result_text = _format_document_type_process(rows[0], departments_by_id)
        await cache_set_text(
            cache_key,
            result_text,
            get_settings().chatbot_metadata_cache_ttl_seconds,
        )
        return result_text
    except Exception as exc:  # noqa: BLE001
        logger.error("get_document_type_process failed: %s", exc)
        return _tool_step_error("get_document_type_process")


@tool
async def get_document_type_process_by_name(query: str) -> str:
    """Tìm loại hồ sơ theo tên gần đúng và mô tả quy trình xét duyệt.

    Args:
        query: Tên hoặc cụm từ mô tả loại đơn, ví dụ 'khiếu nại điểm thi'.
    """
    significant_terms = _query_terms(query)
    if not significant_terms:
        return "Vui lòng cho biết tên hoặc nội dung loại hồ sơ cần xem quy trình."

    search_terms = _candidate_search_terms(query, significant_terms)
    conditions = " OR ".join(
        f"lower(name) LIKE lower(:pattern_{idx}) "
        f"OR lower(coalesce(description, '')) LIKE lower(:pattern_{idx})"
        for idx, _ in enumerate(search_terms)
    )
    sql = text(
        f"""
        SELECT id, name, description, workflow_steps, sla_hours
        FROM document_types
        WHERE is_active = true
          AND ({conditions})
        ORDER BY name ASC
        LIMIT 5
        """
    )
    params = {f"pattern_{idx}": f"%{term}%" for idx, term in enumerate(search_terms)}
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            result = await session.execute(sql, params)
            rows = _rows_from_result(result)

        rows = _rank_document_type_matches(query, significant_terms, rows)
        if not rows:
            return f"Không tìm thấy loại hồ sơ phù hợp với '{query}'."

        first_row = rows[0]
        steps = _normalize_workflow_steps(first_row.get("workflow_steps"))
        departments_by_id = await _fetch_departments_by_ids(_extract_workflow_dept_ids(steps))
        formatted_first_row = _format_document_type_process(first_row, departments_by_id)

        if len(rows) > 1:
            names = ", ".join(f"{row['name']} (mã {row['id']})" for row in rows)
            return (
                "Tìm thấy nhiều loại hồ sơ phù hợp: "
                f"{names}. Dưới đây là quy trình của kết quả đầu tiên.\n\n"
                f"{formatted_first_row}"
            )

        return formatted_first_row
    except Exception as exc:  # noqa: BLE001
        logger.error("get_document_type_process_by_name failed: %s", exc)
        return _tool_step_error("get_document_type_process_by_name")


# ---------------------------------------------------------------------------
# Tool: get_pending_documents
# ---------------------------------------------------------------------------

@tool
async def get_pending_documents(dept_id: str, limit: int = 20) -> str:
    """Get pending documents for a department, sorted by SLA urgency.

    Returns a formatted list showing document ID, label, status, document
    type, and SLA time remaining (or overdue duration). Overdue documents
    appear first.

    Args:
        dept_id: Department ID to filter by.
        limit:   Maximum number of documents to return (default 20).
    """
    limit = _clamp_limit(limit)
    validated_dept_id = _validated_dept_id(dept_id)
    if validated_dept_id in (None, ""):
        return "Invalid dept_id. Please provide a valid department UUID."

    active_statuses = _active_status_sql_literals()
    sql = text(
        f"""
        SELECT d.id,
               COALESCE(d.file_name, dt.name) AS document_label,
               d.status,
               d.current_dept_id,
               d.doc_type_id,
               d.student_id,
               d.submission_type,
               d.sla_deadline,
               dt.name AS doc_type_name,
               dt.sla_hours,
               d.created_at AS created_at
        FROM documents d
        JOIN document_types dt ON dt.id = d.doc_type_id
        WHERE d.current_dept_id = :dept_id
          AND d.status IN ({active_statuses})
        ORDER BY COALESCE(
            d.sla_deadline,
            d.created_at + (dt.sla_hours * INTERVAL '1 hour')
        ) ASC
        LIMIT :limit
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            result = await session.execute(sql, {"dept_id": validated_dept_id, "limit": limit})
            rows = _rows_from_result(result)
    except Exception as exc:  # noqa: BLE001
        logger.error("get_pending_documents failed: %s", exc)
        return _tool_step_error("get_pending_documents")

    if not rows:
        return f"No pending documents found for department {validated_dept_id}."

    # Sort: overdue first (negative hours remaining), then soonest deadline
    rows.sort(key=_sla_hours_remaining)
    rows = rows[:limit]

    lines = [f"Pending documents for dept {validated_dept_id} ({len(rows)} total):"]
    lines.extend(_fmt_row(r) for r in rows)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: get_document_detail
# ---------------------------------------------------------------------------

@tool
async def get_document_detail(document_id: int, dept_id: str | None = None) -> str:
    """Get full detail of a specific document including its approval history.

    Returns document metadata, form data summary, and a chronological list
    of approval actions taken on the document.

    Args:
        document_id: The unique document ID.
        dept_id: Optional department scope for restricted roles.
    """
    doc_sql = text(
        """
        SELECT d.id,
               COALESCE(d.file_name, dt.name) AS document_label,
               d.status,
               d.current_dept_id,
               d.doc_type_id,
               d.student_id,
               d.submission_type,
               d.sla_deadline,
               dt.name AS doc_type_name,
               dt.sla_hours,
               d.created_at AS created_at
        FROM documents d
        JOIN document_types dt ON dt.id = d.doc_type_id
        WHERE d.id = :doc_id
          AND (:dept_id IS NULL OR d.current_dept_id = :dept_id)
        LIMIT 1
        """
    )
    approval_sql = text(
        """
        SELECT a.id, a.document_id, a.actor_id, a.action, a.step_index,
               a.comment, a.previous_status, a.new_status,
               a.created_at, u.email AS actor_email
        FROM approvals a
        JOIN users u ON u.id = a.actor_id
        WHERE a.document_id = :doc_id
        ORDER BY a.step_index ASC, a.created_at ASC
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            doc_result = await session.execute(
                doc_sql, {"doc_id": document_id, "dept_id": dept_id}
            )
            doc_rows = _rows_from_result(doc_result)

            if not doc_rows:
                return f"No document found with ID {document_id}."

            approval_result = await session.execute(approval_sql, {"doc_id": document_id})
            approval_rows = _rows_from_result(approval_result)
    except Exception as exc:  # noqa: BLE001
        logger.error("get_document_detail failed: %s", exc)
        return _tool_step_error("get_document_detail")

    doc = doc_rows[0]
    hrs = _sla_hours_remaining(doc)
    urgency = f"OVERDUE by {abs(hrs):.1f}h" if hrs < 0 else f"{hrs:.1f}h remaining"

    lines = [
        f"Document ID {doc['id']}: {_document_label(doc)}",
        f"  Status       : {_status_label(doc.get('status'))}",
        f"  Type         : {doc.get('doc_type_name', 'N/A')} (SLA {doc.get('sla_hours')}h)",
        f"  Submitted by : user {doc.get('student_id', doc.get('submitter_id'))} | dept {doc.get('current_dept_id', doc.get('dept_id'))}",
        f"  Method       : {doc.get('submission_type', 'N/A')}",
        f"  SLA          : {urgency}",
    ]

    if approval_rows:
        lines.append(f"\nApproval history ({len(approval_rows)} action(s)):")
        for ap in approval_rows:
            lines.append(
                f"  Step {ap.get('step_index', '?')} | {ap.get('actor_email', '?')} "
                f"→ {ap['action']} | {ap.get('comment', '')} "
                f"[{ap.get('previous_status')} → {ap.get('new_status')}]"
            )
    else:
        lines.append("\nNo approval actions recorded yet.")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: get_department_backlog_stats
# ---------------------------------------------------------------------------

@tool
async def get_department_backlog_stats(limit: int = 10) -> str:
    """Get departments ranked by active pending document backlog."""
    limit = _clamp_limit(limit, default=10, maximum=50)
    active_statuses = _active_status_sql_literals()
    sql = text(
        f"""
        SELECT dpt.id::text AS department_id,
               dpt.name AS department_name,
               dpt.code AS department_code,
               COUNT(*) AS pending_count
        FROM documents d
        JOIN departments dpt ON dpt.id = d.current_dept_id
        WHERE d.status IN ({active_statuses})
        GROUP BY dpt.id, dpt.name, dpt.code
        ORDER BY pending_count DESC, dpt.name ASC
        LIMIT :limit
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            result = await session.execute(sql, {"limit": limit})
            rows = _rows_from_result(result)
    except Exception as exc:  # noqa: BLE001
        logger.error("get_department_backlog_stats failed: %s", exc)
        return _tool_step_error("get_department_backlog_stats")

    if not rows:
        return "No department backlog found."

    total = sum(int(row.get("pending_count", 0)) for row in rows)
    lines = [f"Department backlog ranking (total {total} active pending documents):"]
    lines.extend(
        f"  {row.get('department_name') or 'N/A'} ({row.get('department_code') or 'N/A'}) : {row['pending_count']}"
        for row in rows
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: get_workload_stats
# ---------------------------------------------------------------------------

@tool
async def get_workload_stats(dept_id: str | None = None) -> str:
    """Get document count grouped by status for a department or all departments.

    Useful for understanding queue size and backlog distribution. dept_id must be
    a UUID when filtering one department. Omit dept_id or pass "all" for an
    admin-wide view; never pass natural-language text as a UUID.

    Args:
        dept_id: Optional department UUID. Omit, empty string, "all", "*", or
            "tất cả" aggregates all departments.
    """
    dept_id = _validated_dept_id(dept_id)
    if dept_id == "":
        return "Invalid dept_id. Please provide a valid department UUID or omit dept_id for all departments."

    dept_condition = "WHERE current_dept_id = :dept_id" if dept_id is not None else ""
    sql = text(
        f"""
        SELECT status, COUNT(*) AS count
        FROM documents
        {dept_condition}
        GROUP BY status
        ORDER BY count DESC
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            params = {"dept_id": dept_id} if dept_id is not None else {}
            result = await session.execute(sql, params)
            rows = _rows_from_result(result)
    except Exception as exc:  # noqa: BLE001
        logger.error("get_workload_stats failed: %s", exc)
        return _tool_step_error("get_workload_stats")

    scope = f"dept {dept_id}" if dept_id is not None else "all departments"
    if not rows:
        return f"No documents found for {scope}."

    total = sum(int(r.get("count", 0)) for r in rows)
    lines = [f"Workload stats for {scope} (total {total} documents):"]
    for row in rows:
        lines.append(f"  {_status_label(row.get('status')):<24} : {row['count']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: get_user_role_stats
# ---------------------------------------------------------------------------

@tool
async def get_user_role_stats() -> str:
    """Get admin-wide user account counts grouped by role."""
    sql = text(
        """
        SELECT role, COUNT(*) AS count
        FROM users
        GROUP BY role
        ORDER BY role
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            result = await session.execute(sql)
            rows = _rows_from_result(result)
    except Exception as exc:  # noqa: BLE001
        logger.error("get_user_role_stats failed: %s", exc)
        return _tool_step_error("get_user_role_stats")

    if not rows:
        return "No user accounts found."

    total = sum(int(row.get("count", 0)) for row in rows)
    lines = [f"User account stats by role (total {total} accounts):"]
    for row in rows:
        lines.append(f"  {str(row.get('role') or 'N/A'):<12} : {row['count']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: get_sla_alerts
# ---------------------------------------------------------------------------

@tool
async def get_sla_alerts(dept_id: str | None = None, limit: int = 20) -> str:
    """Get documents that are overdue or approaching SLA deadline (within 24h).

    Checks active documents against their document-type SLA hours. Admin users
    may omit dept_id for a global all-department SLA view. Returns overdue docs
    first, then near-breach.

    Args:
        dept_id: Optional department ID to check SLA alerts for.
        limit: Maximum number of alerts to return after urgency sorting.
    """
    limit = _clamp_limit(limit)
    dept_id = _validated_dept_id(dept_id)
    if dept_id == "":
        return "Invalid dept_id. Please provide a valid department UUID or omit dept_id for all departments."

    active_statuses = _active_status_sql_literals()
    dept_condition = "AND d.current_dept_id = :dept_id" if dept_id is not None else ""
    sql = text(
        f"""
        SELECT d.id,
               COALESCE(d.file_name, dt.name) AS document_label,
               d.status,
               d.current_dept_id,
               d.sla_deadline,
               dt.name AS doc_type_name,
               dt.sla_hours,
               d.created_at AS created_at
        FROM documents d
        JOIN document_types dt ON dt.id = d.doc_type_id
        WHERE d.status IN ({active_statuses})
          {dept_condition}
          AND COALESCE(
              d.sla_deadline,
              d.created_at + (dt.sla_hours * INTERVAL '1 hour')
          ) <= (NOW() + INTERVAL '24 hours')
        ORDER BY COALESCE(
            d.sla_deadline,
            d.created_at + (dt.sla_hours * INTERVAL '1 hour')
        ) ASC
        LIMIT :limit
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            params: dict[str, Any] = {"limit": limit}
            if dept_id is not None:
                params = {**params, "dept_id": dept_id}
            result = await session.execute(sql, params)
            rows = _rows_from_result(result)
    except Exception as exc:  # noqa: BLE001
        logger.error("get_sla_alerts failed: %s", exc)
        return _tool_step_error("get_sla_alerts")

    # Keep only overdue or within 24h of breach
    alerts = [r for r in rows if _sla_hours_remaining(r) <= 24]
    alerts.sort(key=_sla_hours_remaining)
    alerts = alerts[:limit]

    scope = f"department {dept_id}" if dept_id is not None else "all departments"
    if not alerts:
        return f"No SLA alerts for {scope}. All documents are within deadline."

    lines = [f"SLA alerts for {scope} ({len(alerts)} document(s)):"]
    for r in alerts:
        hrs = _sla_hours_remaining(r)
        tag = f"OVERDUE by {abs(hrs):.1f}h" if hrs < 0 else f"due in {hrs:.1f}h"
        dept = r.get("current_dept_id") or r.get("dept_id")
        dept_text = f" | dept={dept}" if dept is not None else ""
        lines.append(
            f"  [ID {r['id']}] {_document_label(r)} | {_status_label(r.get('status'))}"
            f"{dept_text} | {tag}"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: search_documents
# ---------------------------------------------------------------------------

@tool
async def search_documents(
    query: str,
    dept_id: str | None = None,
    status: str | None = None,
    limit: int = 20,
) -> str:
    """Search documents by keyword in file name or form data, with optional filters.

    The keyword is matched case-insensitively against the document file name.
    Optionally restrict results by department and/or status. Status accepts DB
    enum values or known Vietnamese labels: "Đang xử lý" -> PROCESSING,
    "Đã nộp" -> SUBMITTED, "Cần bổ sung" -> NEEDS_UPDATE,
    "Từ chối" -> REJECTED, "Đã duyệt hoàn tất" -> APPROVED_FINAL.

    Args:
        query:   Keyword to search for in document titles.
        dept_id: Optional department UUID filter. Omit, "all", or "tất cả" for all departments.
        status:  Optional status filter as a DocumentStatus enum or supported Vietnamese label.
        limit:   Maximum results to return (default 20).
    """
    limit = _clamp_limit(limit)
    dept_id = _validated_dept_id(dept_id)
    if dept_id == "":
        return "Invalid dept_id. Please provide a valid department UUID or omit dept_id for all departments."

    status = _validated_status(status)
    if status == "":
        valid_statuses = ", ".join(VALID_DOCUMENT_STATUSES)
        return f"Invalid status filter. Use one of: {valid_statuses}."

    conditions = ["(d.file_name ILIKE :query OR dt.name ILIKE :query)"]
    params: dict[str, Any] = {"query": f"%{query}%", "limit": limit}

    if dept_id is not None:
        conditions.append("d.current_dept_id = :dept_id")
        params["dept_id"] = dept_id

    if status is not None:
        conditions.append("d.status = :status")
        params["status"] = status

    where_clause = " AND ".join(conditions)
    sql = text(
        f"""
        SELECT d.id,
               COALESCE(d.file_name, dt.name) AS document_label,
               d.status,
               d.current_dept_id,
               dt.name AS doc_type_name,
               dt.sla_hours,
               d.created_at AS created_at
        FROM documents d
        JOIN document_types dt ON dt.id = d.doc_type_id
        WHERE {where_clause}
        ORDER BY d.created_at DESC
        LIMIT :limit
        """
    )
    try:
        factory = get_pipeline_session_factory()
        async with factory() as session:
            result = await session.execute(sql, params)
            rows = _rows_from_result(result)
    except Exception as exc:  # noqa: BLE001
        logger.error("search_documents failed: %s", exc)
        return _tool_step_error("search_documents")

    if not rows:
        return f"No documents found matching '{query}'."

    lines = [f"Search results for '{query}' ({len(rows)} found):"]
    for r in rows:
        dept = r.get("current_dept_id") or r.get("dept_id")
        dept_info = f"dept={dept}" if dept else ""
        lines.append(
            f"  [ID {r['id']}] {_document_label(r)} | status={r['status']} "
            f"| type={r.get('doc_type_name', 'N/A')} {dept_info}"
        )
    return "\n".join(lines)

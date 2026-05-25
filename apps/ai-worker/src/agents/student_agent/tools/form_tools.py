"""Human-in-the-loop trigger tool for student document submission.

This tool does NOT write to the database. It fetches the form schema for a
given document type and returns a JSON envelope that the FastAPI router
detects and surfaces to the frontend, which then renders a dynamic form
widget. The actual submission is handled by the existing backend HTTP API,
not by the agent.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any

from langchain_core.tools import tool
from sqlalchemy import text

from src.core.cache import cache_get_json, cache_set_json
from src.core.config import get_settings
from src.core.db import get_pipeline_engine

logger = logging.getLogger(__name__)

_UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def _form_payload_cache_key(doc_type_id: str) -> str:
    digest = hashlib.sha256(doc_type_id.strip().encode("utf-8")).hexdigest()
    return f"chatbot:student:v1:form_payload:{digest}"


async def load_document_submission_payload(user_id: str, doc_type_id: str) -> dict[str, Any]:
    """Load the frontend form payload for a document submission request."""
    cache_key = _form_payload_cache_key(doc_type_id)
    cached = await cache_get_json(cache_key)
    if isinstance(cached, dict) and cached.get("action") == "show_form":
        return {**cached, "user_id": user_id}

    sql = text(
        """
        SELECT id, name, form_schema, sla_hours, is_active, allow_eform
        FROM document_types
        WHERE id = :doc_type_id
        """
    )
    try:
        engine = get_pipeline_engine()
        async with engine.connect() as conn:
            result = await conn.execute(sql, {"doc_type_id": doc_type_id})
            rows = [dict(r) for r in result.mappings().all()]
    except Exception:  # noqa: BLE001
        logger.exception("load_document_submission_payload failed")
        return {
            "action": "error",
            "message": "Không thể tải biểu mẫu lúc này. Vui lòng thử lại sau.",
        }

    if not rows:
        return {
            "action": "error",
            "message": (
                f"Không tìm thấy loại hồ sơ '{doc_type_id}'. "
                "Vui lòng kiểm tra lại mã loại hồ sơ."
            ),
        }

    row = rows[0]
    if not row.get("is_active", True):
        return {
            "action": "error",
            "message": (
                f"Loại hồ sơ '{row['name']}' hiện đang bị tạm ngưng, "
                "không thể nộp."
            ),
        }

    if not row.get("allow_eform", True):
        return {
            "action": "error",
            "message": (
                f"Loại hồ sơ '{row['name']}' không hỗ trợ nộp biểu mẫu trực tuyến."
            ),
        }

    schema: Any = row.get("form_schema") or {}
    if isinstance(schema, str):
        try:
            schema = json.loads(schema)
        except (ValueError, TypeError):
            schema = {}

    payload = {
        "action": "show_form",
        "doc_type_id": str(row["id"]),
        "doc_type_name": row["name"],
        "form_schema": schema,
        "sla_hours": row.get("sla_hours"),
    }
    await cache_set_json(
        cache_key,
        payload,
        get_settings().chatbot_metadata_cache_ttl_seconds,
    )
    return {**payload, "user_id": user_id}


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def resolve_document_type_ids_by_name(query: str, limit: int = 3) -> list[dict[str, str]]:
    normalized_query = query.strip()
    if not normalized_query:
        return []
    pattern = f"%{_escape_like(normalized_query)}%"

    sql = text(
        """
        SELECT id, name
        FROM document_types
        WHERE is_active = true
          AND allow_eform = true
          AND (
            lower(name) = lower(:query)
            OR lower(name) LIKE lower(:pattern) ESCAPE '\\'
            OR lower(coalesce(description, '')) LIKE lower(:pattern) ESCAPE '\\'
          )
        ORDER BY
          CASE WHEN lower(name) = lower(:query) THEN 0 ELSE 1 END,
          length(name) ASC,
          name ASC
        LIMIT :limit
        """
    )

    try:
        engine = get_pipeline_engine()
        async with engine.connect() as conn:
            result = await conn.execute(
                sql,
                {"query": normalized_query, "pattern": pattern, "limit": limit},
            )
            rows = [dict(r) for r in result.mappings().all()]
    except Exception:  # noqa: BLE001
        logger.exception("resolve_document_type_ids_by_name failed")
        return []

    return [{"id": str(row["id"]), "name": str(row["name"])} for row in rows]


async def load_document_submission_payload_by_identifier(
    user_id: str,
    doc_type_id_or_name: str,
) -> dict[str, Any]:
    normalized_identifier = doc_type_id_or_name.strip()
    if _UUID_PATTERN.match(normalized_identifier):
        return await load_document_submission_payload(user_id, normalized_identifier)

    candidates = await resolve_document_type_ids_by_name(normalized_identifier)
    if not candidates:
        return {
            "action": "error",
            "message": (
                "Không xác định được loại hồ sơ bạn muốn nộp. "
                "Vui lòng nêu đúng tên loại hồ sơ hoặc yêu cầu mình liệt kê các loại hồ sơ đang mở."
            ),
        }

    if len(candidates) > 1:
        names = ", ".join(f"{item['name']} (mã {item['id']})" for item in candidates)
        return {
            "action": "error",
            "message": (
                "Có nhiều loại hồ sơ phù hợp, vui lòng chọn rõ một loại: "
                f"{names}."
            ),
        }

    return await load_document_submission_payload(user_id, candidates[0]["id"])


@tool
async def request_document_submission(user_id: str, doc_type_id: str) -> str:
    """Yêu cầu hiển thị biểu mẫu để sinh viên nộp hồ sơ mới (HITL).

    Tool này chỉ lấy schema biểu mẫu — không ghi dữ liệu. Frontend sẽ
    nhận được payload JSON và hiển thị form tương ứng cho người dùng.

    Args:
        user_id: ID của sinh viên đang yêu cầu nộp.
        doc_type_id: Mã loại hồ sơ muốn nộp (lấy từ get_document_types).
    """
    payload = await load_document_submission_payload_by_identifier(user_id, doc_type_id)
    return json.dumps(payload, ensure_ascii=False)

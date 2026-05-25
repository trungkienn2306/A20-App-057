"""Student agent toolkit — assembles all tools for a given student session.

Unlike the admin/staff toolkit, the student toolkit does NOT use
``SQLDatabaseToolkit``. Every query is hardcoded parameterized SQL inside
``tools/read_tools.py``, so there is no surface for SQL injection or for the
LLM to construct arbitrary queries. The ``user_id`` is enforced at the SQL
layer (every query scopes by ``student_id = :user_id``).
"""
from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import tool

from src.agents.student_agent.tools.form_tools import (
    request_document_submission as _request_document_submission,
)
from src.agents.student_agent.tools.read_tools import (
    get_document_type_process,
    get_document_type_process_by_name,
    get_document_types,
    get_my_document_detail as _get_my_document_detail,
    get_my_documents as _get_my_documents,
)

logger = logging.getLogger(__name__)


def build_toolkit(user_id: str) -> list[Any]:
    """Return the list of tools available to the student agent.

    The ``user_id`` is accepted for API symmetry with the admin toolkit and is
    enforced inside each tool's SQL. Defense-in-depth is provided by
    ``StudentRowFilter`` and ``StudentSQLGuard`` in the security layer.

    Args:
        user_id: Authenticated student's user UUID.

    Returns:
        List of LangChain tool instances ready for ``create_agent``.
    """
    @tool("get_my_documents")
    async def get_my_documents_for_current_student(
        status: str | None = None,
        limit: int = 20,
    ) -> str:
        """Lấy danh sách hồ sơ của sinh viên hiện tại."""
        return await _get_my_documents.ainvoke(
            {"user_id": user_id, "status": status, "limit": limit}
        )

    @tool("get_my_document_detail")
    async def get_my_document_detail_for_current_student(document_id: str) -> str:
        """Lấy chi tiết một hồ sơ thuộc về sinh viên hiện tại."""
        return await _get_my_document_detail.ainvoke(
            {"user_id": user_id, "document_id": document_id}
        )

    @tool("request_document_submission")
    async def request_document_submission_for_current_student(doc_type_id: str) -> str:
        """Yêu cầu hiển thị biểu mẫu nộp đơn cho sinh viên hiện tại."""
        return await _request_document_submission.ainvoke(
            {"user_id": user_id, "doc_type_id": doc_type_id}
        )

    tools: list[Any] = [
        get_my_documents_for_current_student,
        get_my_document_detail_for_current_student,
        get_document_types,
        get_document_type_process,
        get_document_type_process_by_name,
        request_document_submission_for_current_student,
    ]

    logger.debug(
        "student_agent.build_toolkit user_id=%s tools=%s",
        user_id,
        [t.name for t in tools],
    )
    return tools


__all__ = ["build_toolkit"]

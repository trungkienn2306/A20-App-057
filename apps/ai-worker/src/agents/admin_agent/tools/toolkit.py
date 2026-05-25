"""Toolkit builder for Admin/Staff/Approver chatbot (Phase 3).

Assembles a role-appropriate list of LangChain tools:
- Staff / Approver: read-only custom tools
- Admin: read tools + write tools (when available)
"""
from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import tool

from src.agents.admin_agent.tools.read_tools import (
    get_department_backlog_stats,
    get_document_detail,
    get_document_type_process,
    get_document_type_process_by_name,
    get_pending_documents,
    get_sla_alerts,
    get_user_role_stats,
    get_workload_stats,
    search_documents,
)

logger = logging.getLogger(__name__)

_READ_TOOLS = [
    get_pending_documents,
    get_document_detail,
    get_workload_stats,
    get_department_backlog_stats,
    get_sla_alerts,
    search_documents,
    get_user_role_stats,
    get_document_type_process,
    get_document_type_process_by_name,
]

# Write tools are optional — created by a separate agent in a later phase.
try:
    from src.agents.admin_agent.tools.write_tools import get_write_tools as _get_write_tools

    _WRITE_TOOLS = _get_write_tools()
except ImportError:
    _WRITE_TOOLS = []


def _build_scoped_read_tools(dept_id: str) -> list:
    @tool("get_pending_documents")
    async def scoped_get_pending_documents(limit: int = 20) -> str:
        """Get pending documents for the authenticated user's department."""
        return await get_pending_documents.ainvoke({"dept_id": dept_id, "limit": limit})

    @tool("get_document_detail")
    async def scoped_get_document_detail(document_id: int) -> str:
        """Get one document detail only within the authenticated user's department."""
        return await get_document_detail.ainvoke(
            {"document_id": document_id, "dept_id": dept_id}
        )

    @tool("get_workload_stats")
    async def scoped_get_workload_stats() -> str:
        """Get workload statistics for the authenticated user's department."""
        return await get_workload_stats.ainvoke({"dept_id": dept_id})

    @tool("get_sla_alerts")
    async def scoped_get_sla_alerts() -> str:
        """Get SLA alerts for the authenticated user's department."""
        return await get_sla_alerts.ainvoke({"dept_id": dept_id})

    @tool("search_documents")
    async def scoped_search_documents(
        query: str,
        status: str | None = None,
        limit: int = 20,
    ) -> str:
        """Search documents only within the authenticated user's department."""
        return await search_documents.ainvoke(
            {"query": query, "dept_id": dept_id, "status": status, "limit": limit}
        )

    return [
        scoped_get_pending_documents,
        scoped_get_document_detail,
        scoped_get_workload_stats,
        scoped_get_sla_alerts,
        scoped_search_documents,
    ]


def build_toolkit(
    role: str,
    user_id: str,
    dept_id: str | None,
    db: Any,
) -> list:
    """Return a de-duplicated, role-appropriate list of LangChain tools.

    Args:
        role:    User role string — ``'admin'``, ``'staff'``, or ``'approver'``.
        user_id: Authenticated user ID (reserved for future row-level filtering).
        dept_id: User's department ID (reserved for future scoping).
        db:      SQLDatabase instance (reserved for SQLDatabaseToolkit, Phase 4+).

    Returns:
        List of LangChain tool objects with no duplicate names.
    """
    if role == "admin":
        tools = list(_READ_TOOLS)
        if _WRITE_TOOLS:
            tools = tools + list(_WRITE_TOOLS)
    else:
        if dept_id is None:
            raise ValueError("dept_id is required for restricted read tools")
        tools = _build_scoped_read_tools(dept_id)

    tools_by_name: dict[str, Any] = {}
    for item in tools:
        tools_by_name[item.name] = item

    unique = list(tools_by_name.values())
    logger.debug("build_toolkit role=%s tools=%s", role, [t.name for t in unique])
    return unique

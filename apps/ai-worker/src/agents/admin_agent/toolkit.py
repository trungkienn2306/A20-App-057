"""Role-scoped SQL toolkit builder.

Wraps standard LangChain SQL tools with SQLGuard and RowFilter so every
query is validated before hitting the database.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def build_toolkit(
    db: Any,
    llm: Any,
    role: str,
    user_id: str,
    dept_id: str | None,
) -> list[Any]:
    """Build a list of LangChain tools scoped to *role*.

    Admin role:
    - SQL tools are NOT wrapped with SQLGuard (full access).
    - Write tools (create/update departments, document types, workflows) are included.

    Staff role:
    - Only custom read tools are exposed; generic SQL tools are not available.

    Args:
        db: ``SQLDatabase`` instance connected to the target database.
        llm: LLM client used by the toolkit.
        role: ``"admin"`` or ``"staff"``.
        user_id: Authenticated user's ID.
        dept_id: Department ID for staff users.

    Returns:
        List of tool instances ready for use in a LangChain agent.
    """
    if role == "admin":
        from langchain_community.agent_toolkits import SQLDatabaseToolkit

        from src.agents.admin_agent.tools.sql_tool_wrapper import (
            create_guarded_schema_tool,
            create_guarded_sql_tool,
            is_sql_query_tool,
            is_sql_schema_tool,
        )
        from src.agents.admin_agent.tools.toolkit import build_toolkit as build_read_toolkit

        base_toolkit = SQLDatabaseToolkit(db=db, llm=llm)
        base_tools = base_toolkit.get_tools()
        sql_tools = []
        for tool in base_tools:
            if is_sql_query_tool(tool):
                sql_tools.append(
                    create_guarded_sql_tool(
                        tool,
                        role=role,
                        user_id=user_id,
                        dept_id=dept_id,
                    )
                )
            elif is_sql_schema_tool(tool):
                sql_tools.append(create_guarded_schema_tool(tool))
            else:
                sql_tools.append(tool)

        read_tools = build_read_toolkit(role=role, user_id=user_id, dept_id=dept_id, db=db)

        # Include custom write tools for admin
        try:
            from src.agents.admin_agent.tools.write_tools import get_write_tools
            write_tools = get_write_tools()
        except ImportError:
            write_tools = []
            logger.warning("build_toolkit: write_tools not available")

        all_tools = sql_tools + read_tools + write_tools
    else:
        from src.agents.admin_agent.tools.toolkit import build_toolkit as build_read_toolkit

        all_tools = build_read_toolkit(
            role=role,
            user_id=user_id,
            dept_id=dept_id,
            db=db,
        )

    tools_by_name: dict[str, Any] = {}
    for item in all_tools:
        tools_by_name[item.name] = item

    unique = list(tools_by_name.values())
    logger.debug("build_toolkit role=%s tools=%s", role, [t.name for t in unique])
    return unique


__all__ = ["build_toolkit"]

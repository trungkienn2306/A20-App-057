"""Unit tests for admin_agent read tools (Phase 3).

All DB interactions are mocked — no real PostgreSQL required.
Follows the Arrange-Act-Assert pattern throughout.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _make_doc(
    *,
    id: int = 1,
    title: str = "Test Doc",
    status: str = "submitted",
    dept_id: int = 10,
    doc_type_id: int = 2,
    submitter_id: int = 5,
    submission_type: str = "online",
    file_url: str | None = None,
    form_data: dict | None = None,
    extracted_data: dict | None = None,
    sla_hours: int = 48,
    doc_type_name: str = "Transcript",
    submitted_at: datetime | None = None,
    sla_deadline: datetime | None = None,
) -> dict:
    created_at = submitted_at or _utcnow()
    return {
        "id": id,
        "title": title,
        "status": status,
        "dept_id": dept_id,
        "doc_type_id": doc_type_id,
        "submitter_id": submitter_id,
        "submission_type": submission_type,
        "file_url": file_url,
        "form_data": form_data or {},
        "extracted_data": extracted_data or {},
        "sla_hours": sla_hours,
        "doc_type_name": doc_type_name,
        "submitted_at": created_at,
        "created_at": created_at,
        "sla_deadline": sla_deadline,
    }


def _make_approval(
    *,
    id: int = 1,
    document_id: int = 1,
    actor_id: int = 3,
    action: str = "approve",
    step_index: int = 0,
    comment: str = "Looks good",
    previous_status: str = "submitted",
    new_status: str = "approved",
    created_at: datetime | None = None,
    actor_email: str = "staff@uni.edu",
) -> dict:
    return {
        "id": id,
        "document_id": document_id,
        "actor_id": actor_id,
        "action": action,
        "step_index": step_index,
        "comment": comment,
        "previous_status": previous_status,
        "new_status": new_status,
        "created_at": created_at or _utcnow(),
        "actor_email": actor_email,
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_session_factory(request):
    """Return an async context manager factory whose .execute() is configurable."""
    rows = getattr(request, "param", [])

    session = AsyncMock()
    mappings_mock = MagicMock()
    mappings_mock.all.return_value = [MagicMock(**{**r, "__getitem__": lambda s, k: r[k]}) for r in rows]

    execute_result = MagicMock()
    execute_result.mappings.return_value = mappings_mock
    session.execute = AsyncMock(return_value=execute_result)

    @asynccontextmanager
    async def _factory():
        yield session

    return _factory, session


def _make_factory_with_side_effects(call_responses: list[list[dict]]):
    """Factory whose .execute() returns different rows on each call."""
    session = AsyncMock()
    call_iter = iter(call_responses)

    async def _execute(*args, **kwargs):
        rows = next(call_iter, [])
        mappings_mock = MagicMock()
        mappings_mock.all.return_value = rows
        result = MagicMock()
        result.mappings.return_value = mappings_mock
        return result

    session.execute = _execute

    @asynccontextmanager
    async def _factory():
        yield session

    return _factory


# ---------------------------------------------------------------------------
# get_pending_documents
# ---------------------------------------------------------------------------

class TestGetPendingDocuments:
    @pytest.mark.asyncio
    async def test_get_pending_documents_filters_by_dept(self):
        """Tool should only return documents matching the given dept_id."""
        # Arrange
        docs = [_make_doc(id=1, dept_id=10), _make_doc(id=2, dept_id=10)]
        factory = _make_factory_with_side_effects([docs])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_pending_documents

            # Act
            result = await get_pending_documents.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        # Assert
        assert "Test Doc" in result
        assert "dept_id=99" not in result  # no cross-dept leakage

    @pytest.mark.asyncio
    async def test_get_pending_documents_sorts_by_sla_urgency(self):
        """Overdue documents should appear before non-overdue ones."""
        # Arrange
        overdue_doc = _make_doc(
            id=1,
            title="Overdue Doc",
            sla_hours=1,
            submitted_at=_utcnow() - timedelta(hours=5),
        )
        fresh_doc = _make_doc(
            id=2,
            title="Fresh Doc",
            sla_hours=72,
            submitted_at=_utcnow(),
        )
        # DB returns fresh first (wrong order) — tool should reorder
        factory = _make_factory_with_side_effects([[fresh_doc, overdue_doc]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_pending_documents

            # Act
            result = await get_pending_documents.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        # Assert — overdue appears before fresh in output
        assert result.index("Overdue Doc") < result.index("Fresh Doc")

    @pytest.mark.asyncio
    async def test_get_pending_documents_sorts_by_sla_deadline_before_created_at_fallback(self):
        older_created_at = _utcnow() - timedelta(hours=40)
        urgent_by_deadline = _make_doc(
            id=3,
            title="Urgent Deadline Doc",
            sla_hours=72,
            submitted_at=_utcnow(),
            sla_deadline=_utcnow() - timedelta(hours=1),
        )
        less_urgent_by_created_at = _make_doc(
            id=4,
            title="Older Created Doc",
            sla_hours=72,
            submitted_at=older_created_at,
            sla_deadline=_utcnow() + timedelta(hours=10),
        )
        fallback_doc = _make_doc(
            id=6,
            title="Fallback SLA Doc",
            sla_hours=1,
            submitted_at=_utcnow() - timedelta(hours=3),
            sla_deadline=None,
        )
        factory = _make_factory_with_side_effects(
            [[less_urgent_by_created_at, urgent_by_deadline, fallback_doc]]
        )

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_pending_documents
            result = await get_pending_documents.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        assert result.index("Fallback SLA Doc") < result.index("Urgent Deadline Doc")
        assert result.index("Urgent Deadline Doc") < result.index("Older Created Doc")

    @pytest.mark.asyncio
    async def test_get_pending_documents_includes_routed_step_documents(self):
        routed_doc = _make_doc(id=5, title="Routed Doc", status="ROUTED_STEP_0")

        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = [routed_doc]
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_pending_documents
            result = await get_pending_documents.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        executed_sql = str(session.execute.call_args.args[0])
        assert "ROUTED_STEP_0" in executed_sql
        assert "ROUTED_STEP_9" in executed_sql
        assert "ROUTED_STEP_10" not in executed_sql
        assert "Routed Doc" in result
        assert "ROUTED_STEP_0" not in result
        assert "Đang xử lý tại bước 1" in result

    @pytest.mark.asyncio
    async def test_get_pending_documents_returns_empty_message_when_none(self):
        """When no documents exist, return a clear 'none found' message."""
        factory = _make_factory_with_side_effects([[]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_pending_documents
            result = await get_pending_documents.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000099"})

        assert "no pending" in result.lower() or "0" in result

    @pytest.mark.asyncio
    async def test_get_pending_documents_rejects_invalid_dept_id_without_db_call(self):
        session = AsyncMock()

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_pending_documents
            result = await get_pending_documents.ainvoke({"dept_id": "not-a-uuid"})

        session.execute.assert_not_called()
        assert "Invalid dept_id" in result

    @pytest.mark.asyncio
    async def test_get_pending_documents_handles_db_error_gracefully(self):
        """DB errors must not propagate — return error string instead."""
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=Exception("connection refused"))

        @asynccontextmanager
        async def _bad_factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_bad_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_pending_documents
            result = await get_pending_documents.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        assert "error" in result.lower()


# ---------------------------------------------------------------------------
# get_document_detail
# ---------------------------------------------------------------------------

class TestGetDocumentDetail:
    @pytest.mark.asyncio
    async def test_get_document_detail_returns_full_info(self):
        """Should return document fields + approval history in one string."""
        # Arrange
        doc = _make_doc(id=42, title="Graduation Certificate")
        approvals = [_make_approval(document_id=42, comment="Approved by dean")]
        factory = _make_factory_with_side_effects([[doc], approvals])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_detail
            result = await get_document_detail.ainvoke({"document_id": 42})

        assert "Graduation Certificate" in result
        assert "Approved by dean" in result

    @pytest.mark.asyncio
    async def test_get_document_detail_returns_not_found_for_missing_doc(self):
        """Missing document should return a clear not-found message."""
        factory = _make_factory_with_side_effects([[]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_detail
            result = await get_document_detail.ainvoke({"document_id": 9999})

        assert "not found" in result.lower() or "no document" in result.lower()

    @pytest.mark.asyncio
    async def test_get_document_detail_handles_db_error_gracefully(self):
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=RuntimeError("timeout"))

        @asynccontextmanager
        async def _bad_factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_bad_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_detail
            result = await get_document_detail.ainvoke({"document_id": 1})

        assert "error" in result.lower()


# ---------------------------------------------------------------------------
# get_department_backlog_stats
# ---------------------------------------------------------------------------

class TestGetDepartmentBacklogStats:
    @pytest.mark.asyncio
    async def test_get_department_backlog_stats_ranks_departments_by_active_documents(self):
        raw_rows = [
            {
                "department_id": "00000000-0000-0000-0000-000000000010",
                "department_name": "Phòng Đào tạo",
                "department_code": "PDT",
                "pending_count": 5,
            },
            {
                "department_id": "00000000-0000-0000-0000-000000000011",
                "department_name": "Phòng Công tác sinh viên",
                "department_code": "CTSV",
                "pending_count": 2,
            },
        ]
        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = raw_rows
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_department_backlog_stats

            result = await get_department_backlog_stats.ainvoke({"limit": 10})

        executed_sql = str(session.execute.call_args.args[0])
        assert "JOIN departments" in executed_sql
        assert "d.status IN" in executed_sql
        assert "APPROVED_FINAL" not in executed_sql
        assert session.execute.call_args.args[1] == {"limit": 10}
        assert "Phòng Đào tạo" in result
        assert "Phòng Công tác sinh viên" in result
        assert result.index("Phòng Đào tạo") < result.index("Phòng Công tác sinh viên")
        assert "5" in result
        assert "2" in result

    @pytest.mark.asyncio
    async def test_get_department_backlog_stats_returns_empty_message_when_none(self):
        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_department_backlog_stats

            result = await get_department_backlog_stats.ainvoke({})

        assert "No department backlog found" in result

    @pytest.mark.asyncio
    async def test_get_department_backlog_stats_handles_db_error_gracefully(self):
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=Exception("db down"))

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_department_backlog_stats

            result = await get_department_backlog_stats.ainvoke({})

        assert "TOOL_STEP_FAILED" in result
        assert "get_department_backlog_stats" in result


# ---------------------------------------------------------------------------
# get_workload_stats
# ---------------------------------------------------------------------------

class TestGetWorkloadStats:
    @pytest.mark.asyncio
    async def test_get_workload_stats_groups_by_status(self):
        """Stats should show count per status for the department."""
        # Arrange — DB returns status-count rows (plain dicts go through mappings())
        raw_rows = [
            {"status": "submitted", "count": 5},
            {"status": "ROUTED_STEP_0", "count": 2},
            {"status": "under_review", "count": 3},
            {"status": "approved", "count": 12},
        ]

        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = raw_rows
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_workload_stats
            result = await get_workload_stats.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        assert "Đã nộp" in result
        assert "5" in result
        assert "Đang xử lý tại bước 1" in result
        assert "ROUTED_STEP_0" not in result
        assert "under_review" in result or "under review" in result.lower()

    @pytest.mark.asyncio
    async def test_get_workload_stats_supports_all_departments_scope(self):
        raw_rows = [{"status": "PROCESSING", "count": 4}]
        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = raw_rows
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_workload_stats
            result = await get_workload_stats.ainvoke({"dept_id": "all"})

        executed_sql = str(session.execute.call_args.args[0])
        assert "WHERE current_dept_id" not in executed_sql
        assert session.execute.call_args.args[1] == {}
        assert "all departments" in result
        assert "Đang xử lý" in result

    @pytest.mark.asyncio
    async def test_get_workload_stats_rejects_invalid_dept_id_without_db_call(self):
        session = AsyncMock()

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_workload_stats
            result = await get_workload_stats.ainvoke({"dept_id": "not-a-uuid"})

        session.execute.assert_not_called()
        assert "Invalid dept_id" in result

    @pytest.mark.asyncio
    async def test_get_workload_stats_handles_db_error_gracefully(self):
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=Exception("db down"))

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_workload_stats
            result = await get_workload_stats.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        assert "error" in result.lower()


# ---------------------------------------------------------------------------
# get_user_role_stats
# ---------------------------------------------------------------------------

class TestGetUserRoleStats:
    @pytest.mark.asyncio
    async def test_get_user_role_stats_groups_users_by_role(self):
        raw_rows = [
            {"role": "ADMIN", "count": 1},
            {"role": "STAFF", "count": 2},
            {"role": "STUDENT", "count": 8},
        ]
        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = raw_rows
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_user_role_stats
            result = await get_user_role_stats.ainvoke({})

        executed_sql = str(session.execute.call_args.args[0])
        assert "FROM users" in executed_sql
        assert "GROUP BY role" in executed_sql
        assert "password" not in executed_sql.lower()
        assert "ADMIN" in result
        assert "STAFF" in result
        assert "STUDENT" in result
        assert "8" in result

    @pytest.mark.asyncio
    async def test_get_user_role_stats_returns_empty_message_when_none(self):
        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_user_role_stats
            result = await get_user_role_stats.ainvoke({})

        assert "No user accounts found" in result

    @pytest.mark.asyncio
    async def test_get_user_role_stats_handles_db_error_gracefully(self):
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=Exception("db down"))

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_user_role_stats
            result = await get_user_role_stats.ainvoke({})

        assert "TOOL_STEP_FAILED" in result
        assert "get_user_role_stats" in result


# ---------------------------------------------------------------------------
# get_sla_alerts
# ---------------------------------------------------------------------------

class TestGetSlaAlerts:
    @pytest.mark.asyncio
    async def test_get_sla_alerts_returns_overdue_docs(self):
        """Overdue documents should appear in the SLA alert output."""
        overdue = _make_doc(
            id=7,
            title="Overdue Cert",
            sla_hours=2,
            submitted_at=_utcnow() - timedelta(hours=10),
            status="submitted",
        )
        factory = _make_factory_with_side_effects([[overdue]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_sla_alerts
            result = await get_sla_alerts.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        assert "Overdue Cert" in result
        assert "overdue" in result.lower() or "exceeded" in result.lower()

    @pytest.mark.asyncio
    async def test_get_sla_alerts_returns_routed_step_docs_using_sla_deadline(self):
        overdue = _make_doc(
            id=9,
            title="Routed Overdue Cert",
            status="ROUTED_STEP_0",
            sla_hours=72,
            submitted_at=_utcnow(),
            sla_deadline=(_utcnow() - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
        )

        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = [overdue]
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_sla_alerts
            result = await get_sla_alerts.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        executed_sql = str(session.execute.call_args.args[0])
        assert "sla_deadline" in executed_sql
        assert "ROUTED_STEP_0" in executed_sql
        assert "error" not in result.lower()
        assert "Routed Overdue Cert" in result
        assert "ROUTED_STEP_0" not in result
        assert "Đang xử lý tại bước 1" in result

    @pytest.mark.asyncio
    async def test_get_sla_alerts_no_alerts_returns_clear_message(self):
        factory = _make_factory_with_side_effects([[]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_sla_alerts
            result = await get_sla_alerts.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        assert "no" in result.lower() or "0" in result

    @pytest.mark.asyncio
    async def test_get_sla_alerts_supports_admin_global_scope(self):
        overdue = _make_doc(
            id=8,
            title="Global Overdue Cert",
            sla_hours=2,
            submitted_at=_utcnow() - timedelta(hours=10),
            status="submitted",
            dept_id=20,
        )
        factory = _make_factory_with_side_effects([[overdue]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_sla_alerts
            result = await get_sla_alerts.ainvoke({"limit": 20})

        assert "all departments" in result
        assert "Global Overdue Cert" in result
        assert "dept=20" in result

    @pytest.mark.asyncio
    async def test_get_sla_alerts_rejects_invalid_dept_id_without_db_call(self):
        session = AsyncMock()

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_sla_alerts
            result = await get_sla_alerts.ainvoke({"dept_id": "not-a-uuid"})

        session.execute.assert_not_called()
        assert "Invalid dept_id" in result

    @pytest.mark.asyncio
    async def test_get_sla_alerts_handles_db_error_gracefully(self):
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=Exception("oops"))

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_sla_alerts
            result = await get_sla_alerts.ainvoke({"dept_id": "00000000-0000-0000-0000-000000000010"})

        assert "error" in result.lower()


# ---------------------------------------------------------------------------
# search_documents
# ---------------------------------------------------------------------------

class TestSearchDocuments:
    @pytest.mark.asyncio
    async def test_search_documents_by_keyword(self):
        """Keyword present in title should surface the document."""
        matched = _make_doc(id=3, title="Math Transcript Request")
        factory = _make_factory_with_side_effects([[matched]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import search_documents
            result = await search_documents.ainvoke({"query": "Math", "dept_id": None, "status": None})

        assert "Math Transcript Request" in result

    @pytest.mark.asyncio
    async def test_search_documents_by_status_filter(self):
        """Status filter should restrict results to matching status."""
        doc = _make_doc(id=4, title="Approved Cert", status="APPROVED_FINAL")
        factory = _make_factory_with_side_effects([[doc]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import search_documents
            result = await search_documents.ainvoke(
                {"query": "Cert", "dept_id": None, "status": "APPROVED_FINAL"}
            )

        assert "Approved Cert" in result
        assert "APPROVED_FINAL" in result

    @pytest.mark.asyncio
    async def test_search_documents_normalizes_vietnamese_status_label(self):
        doc = _make_doc(id=4, title="Processing Cert", status="PROCESSING")
        session = AsyncMock()
        exec_result = MagicMock()
        exec_result.mappings.return_value.all.return_value = [doc]
        session.execute = AsyncMock(return_value=exec_result)

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import search_documents
            result = await search_documents.ainvoke(
                {"query": "Cert", "dept_id": None, "status": "Đang xử lý"}
            )

        assert session.execute.call_args.args[1]["status"] == "PROCESSING"
        assert "Processing Cert" in result

    @pytest.mark.asyncio
    async def test_search_documents_rejects_invalid_status_without_db_call(self):
        session = AsyncMock()

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import search_documents
            result = await search_documents.ainvoke(
                {"query": "Cert", "dept_id": None, "status": "status lạ"}
            )

        session.execute.assert_not_called()
        assert "Invalid status" in result

    @pytest.mark.asyncio
    async def test_search_documents_rejects_invalid_dept_id_without_db_call(self):
        session = AsyncMock()

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import search_documents
            result = await search_documents.ainvoke(
                {"query": "Cert", "dept_id": "not-a-uuid", "status": None}
            )

        session.execute.assert_not_called()
        assert "Invalid dept_id" in result

    @pytest.mark.asyncio
    async def test_search_documents_returns_no_results_message(self):
        factory = _make_factory_with_side_effects([[]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import search_documents
            result = await search_documents.ainvoke(
                {"query": "nonexistent", "dept_id": None, "status": None}
            )

        assert "no" in result.lower() or "0" in result

    @pytest.mark.asyncio
    async def test_search_documents_handles_db_error_gracefully(self):
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=Exception("db error"))

        @asynccontextmanager
        async def _factory():
            yield session

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=_factory,
        ):
            from src.agents.admin_agent.tools.read_tools import search_documents
            result = await search_documents.ainvoke(
                {"query": "test", "dept_id": None, "status": None}
            )

        assert "error" in result.lower()


# ---------------------------------------------------------------------------
# document type workflow tools
# ---------------------------------------------------------------------------

class TestDocumentTypeProcess:
    def _workflow_row(
        self,
        *,
        id: str = "doc-type-1",
        name: str,
        description: str = "",
    ) -> dict:
        return {
            "id": id,
            "name": name,
            "description": description,
            "workflow_steps": [{"name": "Tiếp nhận", "dept_id": "dept-1", "role": "STAFF"}],
            "sla_hours": 72,
        }

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_returns_grounded_workflow(self):
        workflow_row = {
            "id": "doc-type-1",
            "name": "Đơn khiếu nại điểm thi",
            "workflow_steps": [
                {"name": "Tiếp nhận", "dept_id": "dept-1", "role": "STAFF"},
                {"name": "Phê duyệt", "dept_id": "dept-2", "role": "APPROVER"},
            ],
            "sla_hours": 72,
        }
        department_rows = [
            {"id": "dept-1", "name": "Phòng Đào tạo"},
            {"id": "dept-2", "name": "Khoa chuyên môn"},
        ]
        factory = _make_factory_with_side_effects([[workflow_row], department_rows])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_type_process_by_name
            result = await get_document_type_process_by_name.ainvoke({"query": "quy trình xử lý đơn khiếu nại điểm thi"})

        assert "Đơn khiếu nại điểm thi" in result
        assert "Phòng Đào tạo" in result
        assert "Khoa chuyên môn" in result
        assert "STAFF" in result
        assert "APPROVER" in result

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_handles_missing_match(self):
        factory = _make_factory_with_side_effects([[]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_type_process_by_name
            result = await get_document_type_process_by_name.ainvoke({"query": "không tồn tại"})

        assert "Không tìm thấy" in result

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_does_not_match_scholarship_to_leave(self):
        workflow_row = self._workflow_row(name="Đơn xin nghỉ học")
        factory = _make_factory_with_side_effects([[workflow_row]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_type_process_by_name
            result = await get_document_type_process_by_name.ainvoke({"query": "Quy trình xử lý đơn xin học bổng"})

        assert "Không tìm thấy loại hồ sơ phù hợp" in result
        assert "Đơn xin nghỉ học" not in result

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_matches_leave_request(self):
        workflow_row = self._workflow_row(name="Đơn xin nghỉ học")
        factory = _make_factory_with_side_effects([[workflow_row]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_type_process_by_name
            result = await get_document_type_process_by_name.ainvoke({"query": "Quy trình xử lý đơn xin nghỉ học"})

        assert "Loại hồ sơ phù hợp: Đơn xin nghỉ học" in result
        assert "STAFF" in result

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_prefers_exact_phrase(self):
        partial_row = self._workflow_row(id="doc-type-1", name="Đơn xin nghỉ học")
        exact_row = self._workflow_row(id="doc-type-2", name="Đơn xin nghỉ học tạm thời")
        factory = _make_factory_with_side_effects([[partial_row, exact_row]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_type_process_by_name
            result = await get_document_type_process_by_name.ainvoke({"query": "Đơn xin nghỉ học tạm thời"})

        assert "Loại hồ sơ phù hợp: Đơn xin nghỉ học tạm thời" in result
        assert "Dưới đây là quy trình của kết quả đầu tiên" not in result

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_rejects_partial_generic_match(self):
        workflow_row = self._workflow_row(name="Đơn xin nghỉ học")
        factory = _make_factory_with_side_effects([[workflow_row]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_type_process_by_name
            result = await get_document_type_process_by_name.ainvoke({"query": "Quy trình xin học"})

        assert "Không tìm thấy loại hồ sơ phù hợp" in result

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_accepts_name_and_description_terms(self):
        workflow_row = self._workflow_row(
            name="Đơn đề nghị hỗ trợ",
            description="Quy trình xét học bổng khuyến khích học tập",
        )
        factory = _make_factory_with_side_effects([[workflow_row]])

        with patch(
            "src.agents.admin_agent.tools.read_tools.get_pipeline_session_factory",
            return_value=factory,
        ):
            from src.agents.admin_agent.tools.read_tools import get_document_type_process_by_name
            result = await get_document_type_process_by_name.ainvoke({"query": "Quy trình học bổng"})

        assert "Loại hồ sơ phù hợp: Đơn đề nghị hỗ trợ" in result

    @pytest.mark.asyncio
    async def test_get_document_type_process_by_name_requires_significant_terms(self):
        from src.agents.admin_agent.tools import read_tools

        called = False

        def fail_if_called():
            nonlocal called
            called = True
            raise AssertionError("DB should not be queried without significant terms")

        with patch.object(read_tools, "get_pipeline_session_factory", fail_if_called):
            result = await read_tools.get_document_type_process_by_name.ainvoke({"query": "quy trình đơn giấy mẫu"})

        assert "Vui lòng cho biết tên hoặc nội dung loại hồ sơ cần xem quy trình" in result
        assert called is False


# ---------------------------------------------------------------------------
# toolkit
# ---------------------------------------------------------------------------

class TestRoleScopedSqlToolkit:
    def test_staff_does_not_receive_generic_sql_tools(self):
        from src.agents.admin_agent.toolkit import build_toolkit

        tools = build_toolkit(role="staff", user_id="staff-1", dept_id="dept-10", db=None, llm=None)
        tool_names = [t.name for t in tools]

        assert "sql_db_query" not in tool_names
        assert "sql_db_schema" not in tool_names
        assert "sql_db_list_tables" not in tool_names
        assert "get_pending_documents" in tool_names

    def test_staff_scoped_tools_do_not_accept_model_supplied_dept_id(self):
        from src.agents.admin_agent.toolkit import build_toolkit

        tools = build_toolkit(role="staff", user_id="staff-1", dept_id="dept-10", db=None, llm=None)
        args_by_name = {tool.name: set(tool.args) for tool in tools}

        assert "dept_id" not in args_by_name["get_pending_documents"]
        assert "dept_id" not in args_by_name["get_document_detail"]
        assert "dept_id" not in args_by_name["get_workload_stats"]
        assert "dept_id" not in args_by_name["get_sla_alerts"]
        assert "dept_id" not in args_by_name["search_documents"]
        assert "get_user_role_stats" not in args_by_name

    @pytest.mark.asyncio
    async def test_get_document_type_process_uses_shared_cache_key(self, monkeypatch):
        from src.agents.admin_agent.tools import read_tools

        cache_calls: list[str] = []

        async def fake_get(key: str) -> str | None:
            cache_calls.append(key)
            return "cached workflow"

        async def fake_set(key: str, value: str, ttl_seconds: int) -> None:
            raise AssertionError("cache set should not run on hit")

        session = AsyncMock()

        @asynccontextmanager
        async def _factory():
            yield session

        monkeypatch.setattr(read_tools, "get_pipeline_session_factory", lambda: _factory)
        monkeypatch.setattr(read_tools, "cache_get_text", fake_get)
        monkeypatch.setattr(read_tools, "cache_set_text", fake_set)

        result = await read_tools.get_document_type_process.ainvoke({"doc_type_id": "type-1"})

        assert result == "cached workflow"
        assert cache_calls == [read_tools._doc_type_process_cache_key("type-1")]
        session.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_fetch_departments_by_ids_normalizes_cache_key(self, monkeypatch):
        from src.agents.admin_agent.tools import read_tools

        cache_values: dict[str, dict[str, str]] = {}
        cache_keys: list[str] = []

        async def fake_get(key: str) -> dict[str, str] | None:
            cache_keys.append(key)
            return cache_values.get(key)

        async def fake_set(key: str, value: dict[str, str], ttl_seconds: int) -> None:
            cache_values[key] = value

        factory = _make_factory_with_side_effects(
            [[{"id": "dept-1", "name": "Phòng Đào tạo"}, {"id": "dept-2", "name": "Khoa chuyên môn"}]]
        )
        monkeypatch.setattr(read_tools, "get_pipeline_session_factory", lambda: factory)
        monkeypatch.setattr(read_tools, "cache_get_json", fake_get)
        monkeypatch.setattr(read_tools, "cache_set_json", fake_set)

        first = await read_tools._fetch_departments_by_ids(["dept-2", "dept-1", "dept-1"])
        second = await read_tools._fetch_departments_by_ids(["dept-1", "dept-2"])

        assert first == second
        assert cache_keys[0] == cache_keys[1]

    def test_admin_receives_direct_sla_read_tool(self, monkeypatch):
        from src.agents.admin_agent import toolkit as toolkit_module

        class FakeSQLDatabaseToolkit:
            def __init__(self, db, llm):
                self.db = db
                self.llm = llm

            def get_tools(self):
                return []

        monkeypatch.setitem(
            __import__("sys").modules,
            "langchain_community.agent_toolkits",
            MagicMock(SQLDatabaseToolkit=FakeSQLDatabaseToolkit),
        )

        tools = toolkit_module.build_toolkit(
            role="admin",
            user_id="admin-1",
            dept_id=None,
            db=object(),
            llm=object(),
        )
        args_by_name = {tool.name: set(tool.args) for tool in tools}

        assert "get_sla_alerts" in args_by_name
        assert "dept_id" in args_by_name["get_sla_alerts"]
        assert "limit" in args_by_name["get_sla_alerts"]
        assert "get_user_role_stats" in args_by_name
        assert args_by_name["get_user_role_stats"] == set()
        assert "get_document_type_process_by_name" in args_by_name
        assert "query" in args_by_name["get_document_type_process_by_name"]


class TestBuildToolkit:
    def test_build_toolkit_staff_returns_read_tools_only(self):
        """Staff role should not receive write tools."""
        from src.agents.admin_agent.tools.toolkit import build_toolkit
        tools = build_toolkit(role="staff", user_id="1", dept_id="10", db=None)
        tool_names = [t.name for t in tools]
        # All 5 read tools present
        assert "get_pending_documents" in tool_names
        assert "get_document_detail" in tool_names
        assert "get_workload_stats" in tool_names
        assert "get_sla_alerts" in tool_names
        assert "search_documents" in tool_names
        assert "get_user_role_stats" not in tool_names
        assert "get_document_type_process" not in tool_names
        assert "get_document_type_process_by_name" not in tool_names
        assert "create_department" not in tool_names
        assert "update_department" not in tool_names
        assert "create_document_type" not in tool_names
        assert "update_document_type" not in tool_names
        assert "configure_workflow" not in tool_names
        assert "manage_user_role" not in tool_names

    def test_build_toolkit_admin_includes_all_tools(self):
        """Admin role should receive at least the same read tools."""
        from src.agents.admin_agent.tools.toolkit import build_toolkit
        tools = build_toolkit(role="admin", user_id="1", dept_id="10", db=None)
        tool_names = [t.name for t in tools]
        assert "get_pending_documents" in tool_names
        assert "get_document_detail" in tool_names
        assert "get_user_role_stats" in tool_names

    def test_build_toolkit_no_duplicate_tools(self):
        """Tool names must be unique in the returned list."""
        from src.agents.admin_agent.tools.toolkit import build_toolkit
        tools = build_toolkit(role="admin", user_id="1", dept_id="10", db=None)
        names = [t.name for t in tools]
        assert len(names) == len(set(names)), "Duplicate tool names detected"

"""Few-shot examples for the admin/staff chatbot."""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Staff examples — read-only, department-scoped
# ---------------------------------------------------------------------------

STAFF_EXAMPLES: list[dict[str, str]] = [
    {
        "question": "How many requests are pending?",
        "thought": "The user asks for the number of pending requests in their own department.",
        "sql": "SELECT COUNT(*) AS pending_count FROM documents WHERE status = 'SUBMITTED' AND current_dept_id = {dept_id}",
        "answer": "There are currently [N] pending requests in your department.",
    },
    {
        "question": "Show pending requests from this week.",
        "thought": "Filter pending requests from the last 7 days and restrict by current_dept_id.",
        "sql": (
            "SELECT id, file_name, created_at, status FROM documents "
            "WHERE status = 'SUBMITTED' AND current_dept_id = {dept_id} "
            "AND created_at >= NOW() - INTERVAL '7 days' "
            "ORDER BY created_at DESC LIMIT 50"
        ),
        "answer": "Here is the list of pending requests this week:\n| ID | File Name | Created At | Status |\n|...",
    },
    {
        "question": "Which requests have been waiting the longest?",
        "thought": "Compute elapsed time from submission to now and sort descending.",
        "sql": (
            "SELECT id, file_name, created_at, "
            "EXTRACT(EPOCH FROM (NOW() - created_at))/3600 AS hours_pending "
            "FROM documents WHERE status = 'SUBMITTED' AND current_dept_id = {dept_id} "
            "ORDER BY hours_pending DESC LIMIT 10"
        ),
        "answer": "The longest-waiting request is [title], pending for [N] hours.",
    },
    {
        "question": "Show request status statistics for my department.",
        "thought": "Use GROUP BY status to count requests by status.",
        "sql": (
            "SELECT status, COUNT(*) AS total FROM documents "
            "WHERE current_dept_id = {dept_id} GROUP BY status ORDER BY total DESC"
        ),
        "answer": "Request status breakdown for your department:\n| Status | Count |\n|...",
    },
]

# ---------------------------------------------------------------------------
# Admin examples — read + write with confirmation
# ---------------------------------------------------------------------------

ADMIN_EXAMPLES: list[dict[str, str]] = [
    {
        "question": "Create a new Computer Science faculty department.",
        "thought": (
            "The user wants to create a new department. This is a write action — "
            "show a summary and wait for confirmation."
        ),
        "confirmation_summary": (
            "Do you want to create a new department with the following details?\n"
            "- Name: Computer Science Faculty\n- Type: FACULTY\n"
            "Type 'Approve' to confirm or 'Cancel' to skip."
        ),
        "sql": "INSERT INTO departments (name, type) VALUES ('Computer Science Faculty', 'FACULTY')",
        "answer": "Department 'Computer Science Faculty' was created successfully.",
    },
    {
        "question": "Update the leave-of-absence document type SLA to 48 hours.",
        "thought": (
            "This is an UPDATE operation on the document_types table — confirmation is required first."
        ),
        "confirmation_summary": (
            "Do you want to apply this update?\n"
            "- Document type: Leave of Absence\n- sla_hours: 48\n"
            "Type 'Approve' to confirm."
        ),
        "sql": "UPDATE document_types SET sla_hours = 48 WHERE name = 'Leave of Absence'",
        "answer": "SLA for 'Leave of Absence' has been updated to 48 hours.",
    },
    {
        "question": "Show total requests per department for this month.",
        "thought": "Read-only query — no confirmation required.",
        "sql": (
            "SELECT d.name AS department, COUNT(doc.id) AS total "
            "FROM departments d LEFT JOIN documents doc "
            "ON doc.current_dept_id = d.id "
            "AND doc.created_at >= DATE_TRUNC('month', NOW()) "
            "GROUP BY d.name ORDER BY total DESC"
        ),
        "answer": "Department request statistics for this month:\n| Department | Requests |\n|...",
    },
    {
        "question": "How many users are there by role?",
        "thought": "Use GROUP BY role on the users table — read-only.",
        "sql": "SELECT role, COUNT(*) AS total FROM users GROUP BY role ORDER BY total DESC",
        "answer": "User distribution by role:\n| Role | Count |\n|...",
    },
]

__all__ = ["STAFF_EXAMPLES", "ADMIN_EXAMPLES"]

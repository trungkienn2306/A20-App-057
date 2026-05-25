# Plan: Feed Tool-Step Error Context Back to Agent and Fix SQL Schema Drift

## Problem summary

PostgreSQL logs show the admin/chat agent is executing schema-invalid SQL such as:

```sql
SELECT dept_id, COUNT(*) AS count FROM documents GROUP BY dept_id;
SELECT department_id, COUNT(*) AS count FROM documents GROUP BY department_id;
SELECT * FROM requests WHERE user_id = '...';
```

The actual backend schema uses `documents.current_dept_id` for department scope and `documents.student_id` for owner scope. There is no `requests` table.

After reviewing the agent code, this is not only a prompt/schema issue. The agent calls tools step-by-step, and when a tool step fails, the current error feedback is either too generic or appears too late after the database has already logged the error. The next agent step needs structured context from the failed tool call so it can repair its query instead of repeating or guessing another invalid column.

## Current findings

| Area | File | Finding |
|---|---|---|
| Admin agent tool setup | `apps/ai-worker/src/agents/admin_agent/toolkit.py` | Admin still receives raw `SQLDatabaseToolkit` tools without `SQLGuard`/`RowFilter`, despite module docstring saying tools are wrapped. |
| Staff/admin curated tools | `apps/ai-worker/src/agents/admin_agent/tools/toolkit.py` | Curated tools exist and are used for staff, but admin bypasses them through the top-level toolkit. |
| Tool error feedback | `apps/ai-worker/src/agents/admin_agent/agent.py` | `_ToolErrorMiddleware` catches raised exceptions but replaces them with a generic message, losing failed tool name, args, SQL, DB error, and schema correction hints. |
| SQL guard | `apps/ai-worker/src/agents/admin_agent/security/sql_guard.py` | Blocks dangerous keywords/writes, but does not validate table/column names against the real schema. |
| Row filter | `apps/ai-worker/src/agents/admin_agent/security/row_filter.py` | Uses `current_dept_id` internally, but comments/docstrings still mention `dept_id`; filter applies only where called. |
| Prompt examples | `apps/ai-worker/src/agents/admin_agent/prompts/examples.py` | Few-shot examples teach invalid schema: `dept_id`, `submitted_at`, `title`, `doc.dept_id`. |
| Admin read tools | `apps/ai-worker/src/agents/admin_agent/tools/read_tools.py` | Hardcoded SQL uses invalid columns: `d.title`, `d.dept_id`, `d.submitter_id`, `submitted_at`, and lowercase statuses. |
| Student agent toolkit | `apps/ai-worker/src/agents/student_agent/toolkit.py` | Student agent avoids generic SQL and uses hardcoded parameterized tools; this is the safer pattern to keep. |

## Desired behavior

When a tool step fails because of schema drift or invalid SQL:

1. The database should not be hit if the invalid table/column can be detected before execution.
2. The tool result returned to the agent should include enough structured context to repair the next step.
3. The agent should retry using canonical schema names instead of guessing aliases.
4. The final user answer should be safe and concise, without leaking stack traces or connection details.

Example tool feedback to the agent:

```text
SCHEMA_ERROR
Tool: sql_db_query
Failed SQL: SELECT dept_id, COUNT(*) AS count FROM documents GROUP BY dept_id;
Reason: column documents.dept_id does not exist.
Correction: use documents.current_dept_id for department scope.
Allowed documents columns: id, student_id, doc_type_id, current_step_index, current_dept_id, status, locked_by_id, sla_deadline, created_at, updated_at, ...
Instruction: revise the query and retry once with the corrected schema.
```

## Implementation plan

### Phase 1 — Add canonical schema contract

**Files:**

- Add `apps/ai-worker/src/agents/admin_agent/security/sql_schema_contract.py`
- Update tests under `apps/ai-worker/tests/admin_agent/`

**Actions:**

1. Define an AI-facing allowlist of tables and columns used by admin/staff tools.
2. Include at minimum:
   - `documents.id`
   - `documents.student_id`
   - `documents.doc_type_id`
   - `documents.current_step_index`
   - `documents.current_dept_id`
   - `documents.status`
   - `documents.locked_by_id`
   - `documents.sla_deadline`
   - `documents.file_url`
   - `documents.file_name`
   - `documents.file_size`
   - `documents.content_type`
   - `documents.created_at`
   - `documents.updated_at`
   - `departments.id`, `departments.name`, `departments.code`, `departments.type`
   - `document_types.id`, `document_types.name`, `document_types.workflow_steps`, `document_types.sla_hours`, `document_types.is_active`
   - `users.id`, `users.email`, `users.role`, `users.current_dept_id`, `users.dept_id`, `users.student_id`
   - `approvals.id`, `approvals.document_id`, `approvals.actor_id`, `approvals.action`, `approvals.step_index`, `approvals.dept_id`, `approvals.comment`, `approvals.previous_status`, `approvals.new_status`, `approvals.created_at`
3. Define denied aliases with correction hints:
   - `requests` -> use `documents`
   - `documents.dept_id` -> use `documents.current_dept_id`
   - `documents.department_id` -> use `documents.current_dept_id`
   - `documents.user_id` -> use `documents.student_id`
   - `documents.submitter_id` -> use `documents.student_id`
   - `documents.submitted_at` -> use `documents.created_at`
   - `documents.title` -> use `documents.file_name` or join `document_types.name`, depending on the question
4. Keep this contract small and explicit; do not auto-introspect DB at runtime for every request.

**Verification:**

- Add unit tests that validate allowed canonical columns and return correction hints for known invalid aliases.

---

### Phase 2 — Extend SQLGuard from write-safety to schema-safety

**Files:**

- `apps/ai-worker/src/agents/admin_agent/security/sql_guard.py`
- `apps/ai-worker/tests/admin_agent/test_sql_guard.py`

**Actions:**

1. Keep existing destructive keyword checks.
2. Add read-query schema validation before execution:
   - Reject `FROM requests`, `JOIN requests`, `UPDATE requests`, etc.
   - Reject known invalid columns (`dept_id`, `department_id`, `user_id`, `submitter_id`) when applied to `documents`.
   - Return a structured reason and correction hint.
3. Add a new method such as:

```python
def validate_schema(self, sql: str) -> tuple[bool, SchemaErrorContext | None]:
    ...
```

4. Keep role authorization and schema validation separate internally, but expose a single validation path for tool wrappers.

**Verification:**

- `SELECT dept_id FROM documents` is rejected with `current_dept_id` hint.
- `SELECT department_id FROM documents` is rejected with `current_dept_id` hint.
- `SELECT * FROM requests WHERE user_id = ...` is rejected with `documents.student_id` hint.
- `SELECT current_dept_id, COUNT(*) FROM documents GROUP BY current_dept_id` is allowed.

---

### Phase 3 — Wrap SQLDatabaseToolkit tools with step-aware error feedback

**Files:**

- `apps/ai-worker/src/agents/admin_agent/toolkit.py`
- Possibly add `apps/ai-worker/src/agents/admin_agent/tools/sql_tool_wrapper.py`
- `apps/ai-worker/tests/admin_agent/test_router.py`
- Add `apps/ai-worker/tests/admin_agent/test_sql_tool_wrapper.py`

**Actions:**

1. Stop returning raw `SQLDatabaseToolkit(db, llm).get_tools()` directly for admin.
2. Wrap SQL tools, especially query execution tools, so every call goes through:
   - SQL extraction from tool args.
   - `SQLGuard.validate(...)`.
   - `RowFilter.apply(...)` where applicable.
   - Execution only after validation passes.
   - Structured tool result generation on failure.
3. For pre-execution schema failures, return a tool result that the agent can consume and retry from.
4. For DB errors that still occur after execution, catch common SQLAlchemy/Postgres exceptions and convert them into the same structured tool-step context.
5. Include the failed step context in the tool output, not only in logs.

Suggested result shape for tool output content:

```text
TOOL_STEP_FAILED
step_type: sql_query
recoverable: true
failed_tool: sql_db_query
failed_sql: <sanitized SQL>
error_type: schema_error
error_summary: <short safe reason>
correction_hint: <specific replacement>
allowed_schema_excerpt: <only relevant table columns>
retry_instruction: Revise the SQL using the correction hint and retry once.
```

6. Sanitize literals before including failed SQL in tool output if it contains sensitive values.
7. Add a retry guard to avoid infinite repair loops:
   - Let the agent retry once or twice per user message.
   - If the same schema error repeats, return a final safe failure answer.

**Why this matters:**

The user specifically noted the agent calls tools step-by-step. Therefore the failed step must become part of the next reasoning step as a tool message. A generic message like “Không thể thực hiện công cụ này” is insufficient because the agent has no actionable correction context.

**Verification:**

- Mock a SQL tool call with `SELECT dept_id FROM documents`.
- Assert no DB execution happens.
- Assert the tool output contains `current_dept_id` correction context.
- Assert the next mocked agent step can call a corrected query.

---

### Phase 4 — Improve `_ToolErrorMiddleware` instead of hiding context

**File:**

- `apps/ai-worker/src/agents/admin_agent/agent.py`

**Actions:**

1. Replace the generic caught-exception message with a structured, sanitized tool error.
2. Include:
   - tool name
   - sanitized tool args
   - exception class
   - safe error summary
   - retry instruction
3. If the exception is recognized as SQL/schema-related, include schema-specific correction hints from the schema contract.
4. Keep user-facing final response separate from tool-facing repair context.

Current behavior loses context:

```python
"Tool error: Khong the thuc hien cong cu nay. Vui long kiem tra dau vao va thu lai."
```

Target behavior should preserve repair information for the agent while staying safe:

```text
TOOL_STEP_FAILED
failed_tool: get_workload_stats
error_type: schema_error
error_summary: column documents.dept_id does not exist
correction_hint: use documents.current_dept_id
retry_instruction: call the tool/query again with corrected schema.
```

**Verification:**

- Middleware test catches a raised SQL exception and returns a `ToolMessage` containing actionable context.
- Non-SQL exceptions still return safe, concise tool context.

---

### Phase 5 — Fix hardcoded admin read tools to use real schema

**File:**

- `apps/ai-worker/src/agents/admin_agent/tools/read_tools.py`

**Actions:**

1. Replace `d.dept_id` with `d.current_dept_id`.
2. Replace `d.submitter_id` with `d.student_id`.
3. Replace `submitted_at` with `created_at`.
4. Replace `d.title` with a real display field:
   - Prefer `COALESCE(d.file_name, dt.name)` for document label.
   - Or return `dt.name AS doc_type_name` as the main label.
5. Replace lowercase statuses with actual enum values used by backend, such as `SUBMITTED`, `IN_REVIEW`, `PENDING_AI`, depending on current model/schema.
6. Keep error returns, but make them structured enough for the agent to recover if a query still fails.

Example corrected workload query:

```sql
SELECT status, COUNT(*) AS count
FROM documents
WHERE current_dept_id = :dept_id
GROUP BY status
ORDER BY count DESC;
```

Example corrected pending documents query:

```sql
SELECT d.id,
       COALESCE(d.file_name, dt.name) AS document_label,
       d.status,
       d.current_dept_id,
       d.doc_type_id,
       d.student_id,
       d.submission_type,
       d.file_url,
       d.form_data,
       d.extracted_data,
       dt.name AS doc_type_name,
       dt.sla_hours,
       d.created_at AS submitted_at
FROM documents d
JOIN document_types dt ON dt.id = d.doc_type_id
WHERE d.current_dept_id = :dept_id
  AND d.status IN ('SUBMITTED', 'IN_REVIEW')
ORDER BY d.created_at ASC
LIMIT :limit;
```

**Verification:**

- Add tests for each read tool that assert SQL uses `current_dept_id`, `student_id`, and `created_at`.
- Mock DB execution and assert no invalid column appears in generated SQL.

---

### Phase 6 — Align prompts and examples with retry behavior

**Files:**

- `apps/ai-worker/src/agents/admin_agent/prompts/system.py`
- `apps/ai-worker/src/agents/admin_agent/prompts/examples.py`
- `docs/project/en/admin_agent.md`
- `docs/project/en/student_agent.md` if student wording mentions requests/table names

**Actions:**

1. Remove examples using `dept_id` on `documents`.
2. Remove examples using `submitted_at`, `title`, and `doc.dept_id`.
3. Add explicit schema rules:

```text
Natural-language “requests” means rows in `documents`.
Do not query a `requests` table.
Use `documents.student_id` for owner/user scope.
Use `documents.current_dept_id` for department scope.
Use `documents.created_at` for submission time.
```

4. Add tool-step repair instruction:

```text
If a tool result begins with TOOL_STEP_FAILED or SCHEMA_ERROR, use the failed_sql, correction_hint, and allowed_schema_excerpt to revise the next tool call. Do not repeat the same invalid SQL. Retry only once unless new information is available.
```

**Verification:**

- Prompt tests or snapshot tests assert invalid schema terms are gone from few-shot SQL examples.

---

### Phase 7 — Prefer curated read tools for admin where possible

**Files:**

- `apps/ai-worker/src/agents/admin_agent/toolkit.py`
- `apps/ai-worker/src/agents/admin_agent/tools/toolkit.py`

**Actions:**

1. Decide whether admin should still receive generic SQL tools.
2. Recommended approach:
   - Admin gets curated read tools + write tools by default.
   - Generic SQL tools are disabled or placed behind a feature flag/internal setting.
   - If generic SQL remains, it must be wrapped with schema validation and step-aware error context from Phase 3.
3. Keep staff/approver on scoped curated tools only.

**Tradeoff:**

- Curated tools reduce flexibility but prevent hallucinated SQL.
- Wrapped generic SQL keeps flexibility but requires stronger validation and retry controls.

**Verification:**

- `build_toolkit(role="admin")` test confirms tools are either curated-only or wrapped, never raw `SQLDatabaseToolkit` execution tools.

---

### Phase 8 — End-to-end retry behavior tests

**Files:**

- `apps/ai-worker/tests/admin_agent/test_router.py`
- Add `apps/ai-worker/tests/admin_agent/test_tool_error_recovery.py`

**Test scenarios:**

1. User asks: “thống kê số đơn theo phòng ban”.
   - First agent/tool attempt emits `SELECT dept_id ... FROM documents` in test double.
   - Tool wrapper returns `SCHEMA_ERROR` with `current_dept_id` hint.
   - Agent retries with `SELECT current_dept_id ...`.
   - Final answer is successful.

2. User asks: “show requests của user ...”.
   - First attempt uses `FROM requests WHERE user_id = ...`.
   - Tool wrapper returns `SCHEMA_ERROR` with `documents.student_id` hint.
   - Agent retries against `documents`.

3. Repeated same invalid SQL.
   - Retry budget is exhausted.
   - Final answer says the query could not be completed safely.
   - No repeated DB log spam.

4. Staff role query.
   - Any documents query receives `current_dept_id = <staff dept>`.
   - Invalid manual `dept_id` does not bypass scoping.

**Verification commands:**

```bash
cd apps/ai-worker
pytest tests/admin_agent/test_sql_guard.py tests/admin_agent/test_row_filter.py tests/admin_agent/test_tool_error_recovery.py
```

---

## Rollout order

| Step | Change | Risk | Reason |
|---|---|---:|---|
| 1 | Add schema contract + tests | Low | Pure validation foundation. |
| 2 | Add schema validation to `SQLGuard` | Medium | Blocks bad SQL before DB log spam. |
| 3 | Wrap generic SQL tools with structured error feedback | Medium | Enables agent self-repair per tool step. |
| 4 | Fix `_ToolErrorMiddleware` context loss | Low | Improves recovery for all tools. |
| 5 | Fix hardcoded admin read tool SQL | Medium | Removes existing guaranteed schema failures. |
| 6 | Update prompts/examples | Low | Prevents model from learning wrong schema. |
| 7 | Disable or feature-flag raw generic SQL for admin | Medium/High | Product behavior change, but safest long-term. |
| 8 | Add E2E retry tests | Low | Verifies the user-visible behavior. |

## Success criteria

- Invalid SQL using `documents.dept_id`, `documents.department_id`, or `requests` is rejected before hitting PostgreSQL.
- Tool output feeds structured failure context back to the agent.
- The next agent step uses the previous step’s `failed_sql`, `correction_hint`, and `allowed_schema_excerpt` to retry with canonical schema.
- The same invalid SQL is not repeated more than the configured retry budget.
- Admin/staff read tools use `documents.current_dept_id`, `documents.student_id`, and `documents.created_at` consistently.
- Few-shot examples no longer teach invalid schema.
- PostgreSQL logs no longer show the reported invalid schema errors during normal chatbot use.

## Non-goals

- Do not rewrite the entire agent architecture in one pass.
- Do not add broad automatic SQL rewriting for arbitrary SQL syntax; prefer validation plus explicit repair context.
- Do not expose raw database errors or connection details to end users.
- Do not weaken role scoping or write-confirmation behavior.

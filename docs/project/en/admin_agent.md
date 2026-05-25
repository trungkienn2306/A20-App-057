# Admin Agent Documentation

## Purpose

The admin agent is an AI assistant for staff, approvers, and admins. It answers operational questions about document queues, workload, SLA risks, and document details. For admins, it can also prepare controlled write actions that require explicit confirmation before execution.

## Runtime location

| Item | Value |
|---|---|
| App | `apps/ai-worker` |
| Router prefix | `/api/v1/admin-chat` |
| Main router | `src/agents/admin_agent/router.py` |
| Toolkit builders | `src/agents/admin_agent/toolkit.py`, `src/agents/admin_agent/tools/toolkit.py` |
| Read tools | `src/agents/admin_agent/tools/read_tools.py` |
| SQL guard | `src/agents/admin_agent/security/sql_guard.py`, `src/agents/admin_agent/security/sql_schema_contract.py` |
| Write tools | `src/agents/admin_agent/tools/write_tools.py` |
| Frontend widget | `src/components/admin-chat/AdminChatWidget.tsx` |

## Access control

- Students are blocked.
- Allowed roles are staff, approver, and admin.
- WebSocket auth requires a first message `{ "type": "auth", "token": "<jwt>" }`; query-token auth is rejected.
- Session history is owner-scoped.
- Staff/approver use the shared admin-agent factory in restricted mode.
- Staff/approver receive scoped document read tools with `dept_id` bound server-side; generic SQL tools, document-type workflow lookup tools, and admin write tools are not exposed.
- Admin receives guarded generic SQL read tools, admin-only document-type workflow lookup tools, plus write tools when available.
- Generic SQL tools are read-only and reject non-`SELECT`/`WITH` SQL before database execution.

## Public API

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/admin-chat/sessions` | Create a new admin/staff chat session. |
| `POST` | `/api/v1/admin-chat/message` | Send a non-streaming message. |
| `POST` | `/api/v1/admin-chat/sessions/{session_id}/confirm` | Approve or reject a paused write action for the session owner. |
| `GET` | `/api/v1/admin-chat/sessions/{session_id}/history` | Load persisted history for the session owner. |
| `WS` | `/api/v1/admin-chat/ws/{session_id}` | Streaming chat for staff/approver/admin users. |

## Read tools

The read tools use the current document schema: `documents.current_dept_id` for department scope, `documents.student_id` for owner scope, `documents.created_at` for submission time, and `documents.sla_deadline` as the primary SLA deadline source.

| Tool | Purpose |
|---|---|
| `get_pending_documents` | List active department documents, including routed workflow steps, sorted by SLA urgency. |
| `get_document_detail` | Get document metadata, SLA status, and approval history. |
| `get_workload_stats` | Count documents by status for a department or all departments using user-facing status labels. |
| `get_sla_alerts` | Identify near-deadline or overdue active documents from `sla_deadline`, with a created-at/SLA fallback for older rows. |
| `search_documents` | Search/filter documents by operational criteria. |
| `get_document_type_process` | Admin-only lookup for configured workflow steps by document type ID. |
| `get_document_type_process_by_name` | Admin-only lookup for configured workflow steps by document type name or description. |
| `get_user_role_stats` | Admin-only aggregate count of user accounts grouped by role. |

Workflow/process questions for admins are grounded through the document-type workflow lookup tools instead of inferred from general model knowledge. Name-based workflow lookup filters generic words, scores candidates by exact phrase and significant-term coverage across name/description, and returns no match instead of reusing a weakly related document type. Workflow answers must use the document type name returned by the tool and ask for confirmation or report no configured match when it differs materially from the user's requested type. User-account role count questions are grounded through `get_user_role_stats` instead of document workload tools. Document-type workflow descriptions and department-name lookups use Redis best-effort metadata caching shared with the student agent.

## Admin write tools

| Tool | Purpose | Safety behavior |
|---|---|---|
| `create_department` | Create a department. | Validates name/code/type and uses bound SQL parameters. |
| `update_department` | Update allowed department fields. | Only whitelisted fields are accepted. |
| `create_document_type` | Create a document type with form schema and optional draft workflow. | Allows draft creation and serializes JSON safely. |
| `update_document_type` | Update allowed document type fields. | Uses immutable whitelist of SQL clauses. |
| `configure_workflow` | Configure workflow steps for a document type. | Requires structured non-empty step data. |
| `manage_user_role` | Change staff/approver/admin role or department. | Blocks assigning `student` role through chatbot. |

Deletes are intentionally not implemented in the write tools.

## SQL safety and tool recovery

- Admin generic SQL tools are wrapped before exposure to the agent runtime.
- The wrapper rejects write-capable SQL and known stale schema references before the database is called.
- Natural-language “requests” map to rows in `documents`; there is no chatbot-facing `requests` table.
- Invalid aliases such as `documents.dept_id`, `documents.department_id`, `documents.user_id`, `documents.submitter_id`, `documents.submitted_at`, and `documents.title` return structured correction hints.
- User-table projections are restricted to safe fields only, including columns referenced inside SQL expressions, and credential-like columns are blocked before query execution.
- `users.role` is treated as a PostgreSQL enum; generated SQL must compare it through `role::text` and direct `lower(role)` calls are rejected before database execution.
- Tool failures return sanitized `TOOL_STEP_FAILED` context for the next agent step instead of raw database errors.
- Whitelisted read-only tools use bounded timeout plus one retry by default for transient failures; write tools are not automatically retried because they require explicit confirmation and may have side effects.
- Repeated or unrecoverable failures should be reported safely rather than exposing stack traces or connection details.

## Runtime flow (Mermaid)

```mermaid
flowchart TD
    A["REST /message or WS frame"] --> B["Auth + role check<br/>admin/staff/approver only"]
    B --> C["Ensure session ownership<br/>chat_sessions row exists"]
    C --> D["Rate limit check"]
    D --> D1{"Input guardrail<br/>prompt injection or off-topic?"}
    D1 -->|Blocked| D2["Return refusal<br/>no agent call, no chat-history write"]
    D1 -->|Allowed| E["Pipeline gate<br/>global semaphore + per-session lock"]
    E --> F["Build agent context<br/>approver -> staff"]
    F --> G["Build role toolkit"]

    G --> G1{"Role"}
    G1 -->|Admin| H1["Guarded SQL tools + admin read tools + write tools"]
    G1 -->|Staff/Approver| H2["Dept-scoped read tools only"]

    H1 --> I["Load history from Redis/DB"]
    H2 --> I
    I --> J["run_agent(thread_id='admin:user:session')"]

    J --> K{"Write action pending?"}
    K -->|Yes| L["Return requires_confirmation<br/>payload"]
    K -->|No| M["Return assistant reply"]

    L --> N["Client confirms via REST /confirm<br/>or WS confirmation frame"]
    N --> O["resume_agent(approve/reject)"]
    O --> P["Return final reply"]

    M --> Q["Background persist<br/>user + assistant turns to Redis + Postgres"]
    P --> Q
```

## Confirmation model

Write actions are not executed silently.

1. User asks for a write action.
2. Agent classifies the request as requiring confirmation.
3. The AI worker normalizes pending admin write tool calls into the same confirmation response, whether the runtime pauses through human-in-the-loop middleware or returns a direct tool-call message.
4. API returns `is_write_action=true` and `confirmation_payload`.
4. Frontend opens confirmation modal.
5. User confirms or cancels.
6. The frontend resumes the pending action through the dedicated confirmation API or a WebSocket confirmation frame.
7. Agent/tool executes only after confirmation.

## Typical user journeys

### Staff asks about queue

User: “Which documents are overdue in my department?”

1. Agent uses staff role and department context.
2. Agent calls SLA/queue read tools.
3. Agent returns prioritized documents with user-facing status labels and time remaining.

### Approver asks for document detail

User: “Show me the approval history for document X.”

1. Agent calls `get_document_detail`.
2. Tool returns metadata and chronological approval rows.
3. Agent summarizes actions and current state.

### Admin configures workflow

User: “Set this document type to go through Office then Faculty.”

1. Agent prepares a structured workflow update.
2. Agent returns a confirmation payload.
3. Frontend asks user to confirm.
4. After confirmation, write tool updates the database.

## Memory and persistence

- Sessions are persisted in PostgreSQL `chat_sessions`.
- Turns are persisted in `chat_messages`.
- History endpoint enforces session ownership.
- Agent checkpointer is initialized during AI worker startup.
- Admin-agent calls are serialized per chat session so overlapping WebSocket or REST requests cannot corrupt a shared thread checkpoint.
- Langfuse tracing uses a deterministic trace ID derived from the chat thread so all turns in one chat session remain grouped under one trace/thread.
- Accepted messages, write confirmations, write executions/cancellations, guardrail blocks, and pipeline errors enqueue sanitized Redis Stream audit events for durable persistence in `chat_audit_logs`.
- Guardrail-blocked user messages return a refusal before model/tool execution and are not written to Redis or PostgreSQL chat history, so blocked prompts are not replayed into later agent context.
- If a durable checkpoint contains an incomplete model tool-call turn, the agent clears that session checkpoint and retries the user request once.

## Rate limiting

REST rate-limit failures return `429`; WebSocket rate-limit failures send an `error` frame. Both include the number of seconds the user should wait before retrying.

## Frontend behavior

The admin chat widget:

- Is mounted in admin and staff layouts.
- Creates or reuses a chat session.
- Loads session history.
- Prefers WebSocket streaming.
- Falls back to REST where implemented.
- Shows confirmation dialog for write actions and clears the spinner while waiting for user approval.
- Renders sanitized Markdown responses, including compact horizontally scrollable tables.
- Shows an explicit processing status while a response is in progress.
- Times out stuck turns after about 50 seconds and offers retry/reset recovery controls.
- Provides suggested prompts for common queue, SLA, user, and workflow questions.
- Dispatches unauthorized events on `401`.

## Security design

- No student access.
- REST and WebSocket auth resolve the JWT subject against the current `users` row before allowing chat session creation or message handling.
- Staff/approver tool schemas do not expose `dept_id`; the authenticated department context is injected by the server.
- Admin-only generic SQL, document-type workflow lookup tools, and write tools are separated from staff/approver scoped read tools.
- Admin generic SQL tools are guarded as read-only and block known stale schema references before execution.
- User account lookups use a strict safe-field projection, including expression-based projections, and never expose password hashes, tokens, salts, secrets, or credential-like fields; role statistics return aggregate counts only.
- REST and WebSocket message paths run an input guardrail before model/tool execution. The guardrail blocks prompt-injection, system-prompt/tool-instruction disclosure attempts, and obvious off-topic requests such as politics, medical/legal/financial advice, coding, math, entertainment, and current-events questions.
- Admin and staff system prompts also instruct the model to stay within academic-records administration and refuse unrelated or prompt-injection requests.
- Guardrail audit events preserve a normalized `block_type` while avoiding raw blocked-message persistence in chat history.
- Tool-facing errors are sanitized and structured for retry without exposing raw database errors.
- All write SQL uses parameter binding.
- Allowed update columns are defined in immutable maps.
- Unsupported fields are rejected before database writes.
- The chatbot write surface deliberately excludes delete operations.

## Known implementation notes

- The schema contract intentionally validates a small AI-facing table/column allowlist and known stale aliases; it is not a general SQL parser.
- Router response fields and schema class fields should be synchronized before treating generated OpenAPI as final for chat responses.

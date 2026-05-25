# Student Agent Documentation

## Purpose

The student agent is a role-scoped AI assistant for students. It helps students understand document types, check their own submissions, inspect document details, learn workflow steps, and start a document submission form when appropriate.

## Runtime location

| Item | Value |
|---|---|
| App | `apps/ai-worker` |
| Router prefix | `/api/v1/student-chat` |
| Main router | `src/agents/student_agent/router.py` |
| Toolkit | `src/agents/student_agent/toolkit.py` |
| Read tools | `src/agents/student_agent/tools/read_tools.py` |
| Form tool | `src/agents/student_agent/tools/form_tools.py` |
| Frontend page | `/student/chatbot` |

## Access control

- Only users with role `STUDENT` can access the student chat API.
- WebSocket auth uses a first message `{ "type": "auth", "token": "<jwt>" }`; JWTs are not accepted in the URL query string.
- Session history is owner-scoped.
- Read tools double-filter document access by `student_id = :user_id`.
- The toolkit does not expose a general SQL database toolkit to the LLM.

## Public API

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/student-chat/sessions` | Create a new student chat session. |
| `POST` | `/api/v1/student-chat/message` | Send a non-streaming message. |
| `GET` | `/api/v1/student-chat/sessions/{session_id}/history` | Load persisted history for the session owner. |
| `WS` | `/api/v1/student-chat/ws/{session_id}` | Streaming chat with form-action support. |

## WebSocket event flow

1. Client opens `/api/v1/student-chat/ws/{session_id}`.
2. Client sends auth message.
3. Server replies `auth_ok` when token and role are valid.
4. Client sends chat message.
5. Server may emit `progress` status messages while the agent is searching or generating.
6. For high-confidence document-list prompts, the router can return the `get_my_documents` result directly through the same final response path without invoking LangGraph or the LLM.
7. Otherwise, server streams only assistant/LLM answer tokens via `stream` messages; tool, human, and system chunks are filtered out before reaching the client.
8. Server sends `done` when the answer is complete.
8. If the agent requests a form, server sends a `form_action` payload.
9. Frontend renders the dynamic form.
10. Client submits form through backend document APIs.
11. Client sends `form_result` with `success` and, for successful submissions, `document_id` to resume the agent conversation.

## Student agent activity flow (Mermaid)

```mermaid
flowchart TD
    A["Client opens WS /ws/{session_id}"] --> B["Send auth token"]
    B --> C{"JWT valid + role STUDENT?"}
    C -- No --> C1["Send error and close 1008"]
    C -- Yes --> D["auth_ok + ensure owned session"]

    D --> E["Client sends message"]
    E --> F["Rate limit + input guardrail"]
    F -->|Blocked| F1["Return guardrail error"]
    F -->|Allowed| G{"Direct form request matched?"}

    G -- Yes --> H["Load form payload"]
    H --> I{"Payload action == show_form?"}
    I -- No --> I1["Return fallback error answer"]
    I -- Yes --> J["Store pending form in Redis TTL=600"]
    J --> K["Send form_action(show_form)"]

    G -- No --> G1{"High-confidence document list?"}
    G1 -- Yes --> G2["Call get_my_documents directly"]
    G2 --> S
    G1 -- No --> L["Build agent + load history"]
    L --> M["Run agent stream"]
    M --> N{"request_document_submission interrupt?"}
    N -- Yes --> O["Hydrate payload if needed"]
    O --> P{"Hydration ok?"}
    P -- No --> P1["Return form unavailable answer"]
    P -- Yes --> Q["Store pending form in Redis TTL=600"]
    Q --> K

    N -- No --> R["Stream assistant tokens only"]
    R --> S["Output guardrail"]
    S --> T["Send done + persist turns"]

    K --> U["Client submits/cancels form"]
    U --> V["Send form_result"]
    V --> W{"Pending form exists in Redis?"}
    W -- No --> W1["Return form expired error"]
    W -- Yes --> X{"If success, document matches owner/type/status?"}
    X -- No --> X1["Return verification error"]
    X -- Yes --> Y["Resume agent with approved/rejected"]
    Y --> Z["Clear pending form"]
```

## Tools

| Tool | Capability | Data access |
|---|---|---|
| `get_my_documents` | List current student's submissions by optional status. | Parameterized SQL scoped by `student_id`. |
| `get_my_document_detail` | Fetch detail for one owned document, including safe attachment/form summaries and workflow status history. | Parameterized SQL scoped by `student_id` and document ID; raw file URLs, form values, reviewer identities, and internal approval comments are not exposed. |
| `get_document_types` | List available document types. | Public document type data filtered to active, workflow-configured types. |
| `get_document_type_process` | Describe workflow process for a document type ID. | Document type workflow + department lookup. |
| `get_document_type_process_by_name` | Find and describe workflow process by document type name/query. | Sanitized lexical search with bounded terms. |
| `request_document_submission` | Trigger a form display action for a document type. | Accepts a document type ID or resolvable document type name, then returns a structured form action payload. |

Document type lists, document-type workflow descriptions, department-name lookups, and form schema payloads use Redis best-effort metadata caching. Cached form payloads exclude `user_id`; the current authenticated user ID is added only when returning the payload to the caller. Natural-language document type names are resolved before UUID-based document type lookup so malformed tool inputs do not reach UUID columns. Whitelisted read-only tools use bounded timeout plus one retry by default for transient failures; `request_document_submission` is not automatically retried because it opens a human-in-the-loop form action.

## Typical user journeys

### Ask for status

User: “Hồ sơ của em đang ở bước nào?”

1. Agent calls `get_my_documents` or `get_my_document_detail`.
2. Tool returns only documents owned by the authenticated student.
3. Agent summarizes status, responsible department/step, and next action.

### List recent documents

User: “Liệt kê các hồ sơ gần đây của tôi.”

1. The router recognizes high-confidence document-list wording after input guardrails pass.
2. It calls `get_my_documents` with the authenticated student ID and a bounded limit.
3. It returns the tool's deterministic Vietnamese list through the normal REST or WebSocket final response path, without building the LangGraph agent or calling the LLM.
4. It emits a direct Langfuse trace for this fast path because LangChain callback tracing is bypassed.
5. Low-confidence, detail, form-submission, or action-oriented prompts fall back to the normal agent flow.

### Ask for process

User: “Quy trình xin giấy xác nhận sinh viên như thế nào?”

1. Agent calls `get_document_type_process_by_name`.
2. Tool matches document type and formats workflow steps.
3. Agent explains departments, roles, and SLA in Vietnamese.

### Start submission from chat

User: “Em muốn nộp đơn này.”

1. Agent identifies the document type.
2. Agent calls `request_document_submission`.
3. Router returns a form action.
4. Frontend renders the form widget.
5. Student submits e-form through backend document API.
6. Form result is sent back to the WebSocket to resume conversation.

### Start submission from quick action

1. Student selects the new-submission quick action.
2. Frontend loads active, workflow-configured document types and shows a local picker.
3. Selecting a document type opens the dynamic form directly in the UI without sending a chat message or exposing the document type ID in the conversation.
4. Student submits e-form through backend document API.
5. Because no agent-side form is pending for this local UI flow, cancel and submit actions do not send `form_result` to the WebSocket.

## Memory and persistence

- Chat sessions are stored in `chat_sessions`.
- Chat messages are stored in `chat_messages`.
- Agent checkpointer is initialized during AI worker startup.
- Session ownership is checked before loading history or writing messages.
- Langfuse tracing uses a deterministic trace ID derived from the chat thread so all turns in one chat session remain grouped under one trace/thread; high-confidence direct document-list responses emit their own trace because they do not invoke LangGraph or LangChain callbacks.
- Accepted messages, guardrail blocks, form submit/cancel events, and pipeline errors enqueue sanitized Redis Stream audit events for durable persistence in `chat_audit_logs`.
- Input guardrail blocks are persisted to chat history with a fixed marker instead of the raw blocked prompt.

## Guardrails

- Role enforcement blocks non-students.
- Row-level filters prevent cross-student document access.
- SQL is hardcoded and parameterized.
- Runtime input guardrails run before REST and WebSocket messages reach the agent; blocked messages return a guardrail response, persist only a fixed blocked-message marker, and do not invoke tools or the LLM pipeline.
- Student topic guardrails restrict the assistant to university administrative records: hồ sơ, đơn từ, biểu mẫu, required documents, processing workflow, responsible offices/faculties, processing deadlines, request status, and academic appeal workflows such as exam-score complaints or grade review requests.
- Off-topic prompts such as politics/current events, territorial disputes, math solving, programming, medical/legal/financial advice, entertainment, and general knowledge are refused and redirected back to student document-workflow topics.
- NeMo Guardrails input rails are lazy-loaded after deterministic heuristic checks pass; NeMo combines deterministic input subflows with semantic self-checking for prompt-injection, instruction-disclosure, off-topic, and PII attempts.
- Runtime output guardrails run before REST responses, WebSocket stream replay, and conversation persistence. Sanitized output is returned when possible; blocked output uses the configured fallback response and is not persisted as a normal assistant turn.
- Guardrail failures fail closed with the fallback response.
- WebSocket auth failure closes with policy code `1008`.

## Rate limiting

REST rate-limit failures return `429`; WebSocket rate-limit failures send an `error` frame. Both include the number of seconds the user should wait before retrying.

## Frontend behavior

The `/student/chatbot` page:

- Requires access token and student role.
- Creates a session via REST.
- Opens a WebSocket for streaming.
- Appends streamed assistant tokens.
- Renders embedded dynamic form actions.
- Opens the new-submission document type picker as a local UI action; selecting a type creates the pending form state directly instead of sending a chat prompt.
- Can submit form results and resume the conversation.
- Provides retry/reconnect behavior for supported failures.
- Shows quick action prompts for common status lookup, new submission, document type, and process questions.

## Known implementation notes

- Student chat response schemas are defined in `src/agents/student_agent/schemas.py` and include `answer`, `intent`, `session_id`, `requires_form`, `form_payload`, and `timestamp`.
- Student agent tools are read-heavy; actual document submission still goes through backend document APIs, not direct agent writes.

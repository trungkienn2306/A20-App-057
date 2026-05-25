# API Documentation

## Base services

| Service | Base path | Purpose |
|---|---|---|
| Backend API | `/api/v1` | Auth, admin management, document workflow, notifications, integrations. |
| AI Worker | `/api/v1` | Student chat, admin/staff chat, RAG query. |

Backend OpenAPI is configured at `/api/openapi.json`, Swagger UI at `/api/docs`, and ReDoc at `/api/redoc`.

All backend datetime response fields use ISO 8601 strings with an explicit UTC offset, for example `2026-05-16T10:00:00+00:00`.

## Authentication

Most protected endpoints require `Authorization: Bearer <access_token>`.

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public | Register a student account. |
| `POST` | `/api/v1/auth/login` | Public | Login and receive access/refresh tokens. |
| `POST` | `/api/v1/auth/refresh` | Public | Exchange refresh token for a new access token. |

### Auth models

- `LoginRequest`: email, password.
- `RegisterRequest`: email, password, full name, optional student metadata.
- `TokenResponse`: access token, refresh token, token type, user context.

## Departments

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/departments` | Public | List public departments. |
| `GET` | `/api/v1/departments/{dept_id}` | Public | Get public department detail. |
| `POST` | `/api/v1/admin/departments` | Admin | Create department. |
| `GET` | `/api/v1/admin/departments` | Admin | Paginated department list. |
| `GET` | `/api/v1/admin/departments/{dept_id}` | Admin | Get department by ID. |
| `PUT` | `/api/v1/admin/departments/{dept_id}` | Admin | Update department. |
| `DELETE` | `/api/v1/admin/departments/{dept_id}` | Admin | Delete department. |

## Document types

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/document-types` | Public | List active, workflow-configured public document types. |
| `GET` | `/api/v1/document-types/{doc_type_id}` | Public | Get active, workflow-configured public document type detail. |
| `GET` | `/api/v1/document-types/{doc_type_id}/sample/url` | Public | Get sample document URL for an active, workflow-configured document type. |
| `POST` | `/api/v1/admin/document-types` | Admin | Create document type. |
| `GET` | `/api/v1/admin/document-types` | Admin | Paginated document type list. |
| `GET` | `/api/v1/admin/document-types/{doc_type_id}` | Admin | Get document type by ID. |
| `PUT` | `/api/v1/admin/document-types/{doc_type_id}` | Admin | Update document type metadata/form settings. |
| `PUT` | `/api/v1/admin/document-types/{doc_type_id}/workflow` | Admin | Update workflow steps. |
| `GET` | `/api/v1/admin/document-types/{doc_type_id}/sample/url` | Admin | Get sample URL. |
| `POST` | `/api/v1/admin/document-types/{doc_type_id}/sample` | Admin | Upload sample file. |
| `DELETE` | `/api/v1/admin/document-types/{doc_type_id}/sample` | Admin | Delete sample file/metadata. |
| `PATCH` | `/api/v1/internal/doc-types/{doc_type_id}` | Internal API key | AI-worker callback update for document type sample processing/readiness. |

### Document type models

- `DocumentTypeCreate`: name, description, SLA, scan/e-form flags, form fields, and optional workflow steps; an empty workflow creates an admin draft.
- `DocumentTypeUpdate`: partial update of document type metadata.
- `WorkflowUpdateRequest`: ordered non-empty workflow steps.
- `DocumentTypeRead`: persisted document type including workflow and form schema.
- `SampleUploadResponse`: async sample-file processing status.

## Users

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/admin/users` | Admin | Paginated/filterable user list. |
| `POST` | `/api/v1/admin/users` | Admin | Create user. |
| `GET` | `/api/v1/admin/users/{user_id}` | Admin | Get user by ID. |
| `PUT` | `/api/v1/admin/users/{user_id}` | Admin | Update user fields, role, status, or department. |

## Admin stats

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/admin/stats` | Admin | Dashboard counts and operational statistics. |

## Documents

### Student endpoints

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/api/v1/documents/upload` | Student | Upload a file submission with `doc_type_id` and optional `form_data`. |
| `POST` | `/api/v1/documents/e-form` | Student | Submit a dynamic e-form. |
| `GET` | `/api/v1/documents/e-form/schema/{doc_type_id}` | Student | Get e-form schema for a document type. |
| `GET` | `/api/v1/documents/my` | Student | List current student's documents. |
| `GET` | `/api/v1/documents/{document_id}` | Student/Staff/Approver/Admin | Get document detail with role-aware access checks. |

Student upload and e-form submissions only accept active document types with configured workflow steps; inactive or workflow-less draft types return validation errors instead of creating documents.

`POST /api/v1/documents/e-form` accepts `multipart/form-data` with `doc_type_id`, JSON `form_data`, and optional files named `file__{field_id}` for schema `FILE_UPLOAD` fields. FILE_UPLOAD values are persisted only from server-side multipart uploads; client-supplied URLs inside `form_data` are ignored and fail required-file validation when no matching upload is present.

### Staff/admin workflow endpoints

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/documents/grouped` | Staff/Approver/Admin | Department queue grouped by document type. |
| `GET` | `/api/v1/documents/review-history` | Staff/Approver/Admin | Review history with pagination/filtering. |
| `POST` | `/api/v1/documents/{document_id}/claim` | Staff/Approver/Admin | Claim a document for review. |
| `DELETE` | `/api/v1/documents/{document_id}/claim` | Staff/Approver/Admin | Release claim. |
| `POST` | `/api/v1/documents/{document_id}/workflow-action` | Staff/Approver/Admin | Apply workflow action. |
| `PATCH` | `/api/v1/internal/documents/{document_id}` | Internal API key | AI-worker callback update for OCR/extraction/analysis. |

### Workflow action model

`WorkflowActionRequest` includes action, comment, and any action-specific metadata. Valid actions are driven by workflow/state logic and include approve, reject, request revision, verify, and transfer paths where supported. Documents in `PENDING_AI` are not generally actionable, but staff, approver, and admin users in scope may reject them with a comment.

## Notifications

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/notifications` | Authenticated | List current user's notifications. |
| `PATCH` | `/api/v1/notifications/read-all` | Authenticated | Mark current user's notifications as read. |

## Health

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Lightweight liveness check with application version and environment. |
| `GET` | `/api/ready` | Public / infrastructure | Readiness check for database and Redis dependencies. Production responses only expose `status`; non-production responses include dependency details. |

## Integrations

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/integrations/mock/student-sis/{student_id}` | Staff/Admin context | Mock SIS student lookup. |
| `GET` | `/api/v1/integrations/mock/staff-hrm/{staff_id}` | Admin/Staff context | Mock HRM staff lookup. |

## AI Worker: Operations

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/healthz` | Public/internal probe | Process liveness for the AI Worker API command. |
| `GET` | `/readyz` | Internal probe | Readiness check for runtime config, Redis, and backend reachability; production response omits per-dependency details. |
| `GET` | `/metrics` | Internal/ops | Lightweight JSON counters/gauges for queue, audit, and route instrumentation. |

The same AI Worker image/config also supports the Celery job command (`celery -A src.worker worker`) and audit consumer command (`python -m src.workers.audit_consumer`) without splitting service ownership.

## AI Worker: Student chat

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/api/v1/student-chat/sessions` | Student | Create a student chat session. |
| `POST` | `/api/v1/student-chat/message` | Student | Send a non-streaming message. |
| `GET` | `/api/v1/student-chat/sessions/{session_id}/history` | Student owner | Load persisted session history. |
| `WS` | `/api/v1/student-chat/ws/{session_id}` | Student owner | Streaming chat with first-message JWT auth and HITL form events. |

### Student websocket events

- Client auth: `{ "type": "auth", "token": "<jwt>" }`.
- Server auth success: `auth_ok`.
- Server progress: `progress` with a user-visible status message.
- Server streaming: `stream` with real agent/LLM token chunks.
- Server completion: `done`.
- Server form request: `form_action` with form payload.
- Client form completion: `form_result`; successful form submissions include `document_id`, and the AI worker verifies that the document belongs to the student, matches the pending document type, and is still in an active submission status before resuming the agent.
- Error: `error`.

Rate-limited REST requests return `429` and WebSocket rate-limit errors use an `error` frame; both include a user-facing retry window such as `Rate limit exceeded. Please try again in N seconds.`.

## AI Worker: Admin/staff chat

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/api/v1/admin-chat/sessions` | Staff/Approver/Admin | Create chat session. |
| `POST` | `/api/v1/admin-chat/message` | Staff/Approver/Admin | Send non-streaming message. |
| `POST` | `/api/v1/admin-chat/sessions/{session_id}/confirm` | Session owner | Approve or reject a paused admin write action. |
| `GET` | `/api/v1/admin-chat/sessions/{session_id}/history` | Session owner | Load persisted history. |
| `WS` | `/api/v1/admin-chat/ws/{session_id}` | Staff/Approver/Admin | Streaming chat with first-message JWT auth and confirmation frames. |

Staff/approver chat uses scoped read tools with department context bound by the AI worker. Admin-only write actions return confirmation metadata before execution. The frontend handles confirmation through a modal, then resumes the pending write through the dedicated confirmation API or WebSocket confirmation frame rather than a synthetic normal chat message.

Rate-limited REST requests return `429` and WebSocket rate-limit errors use an `error` frame; both include a user-facing retry window such as `Rate limit exceeded. Please try again in N seconds.`.

## AI Worker: RAG

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/api/v1/rag/query` | Authenticated + rate limited | Ask a retrieval-augmented question. |

### RAG request

```json
{
  "query": "Quy trình xin giấy xác nhận sinh viên như thế nào?",
  "session_id": "optional-session-id",
  "top_k": 8
}
```

### RAG response

```json
{
  "answer": "...",
  "citations": [
    {
      "chunk_id": "uet-policy-001#chunk-3",
      "document_name": "Student Handbook",
      "legal_path": "Academic Procedures > Confirmation Letter",
      "page_start": 2,
      "page_end": 2
    }
  ],
  "metadata": {
    "candidate_count": 8,
    "text_candidate_count": 8,
    "reranked_count": 8,
    "context_chunk_count": 8,
    "graph_evidence_count": 2,
    "graph_status": "success",
    "graph_error_type": null,
    "rerank_status": "success",
    "rerank_error_type": null
  }
}
```

## Error model

The backend uses FastAPI HTTP errors plus `ErrorResponse`/`SuccessResponse` wrappers in selected endpoints. Common statuses:

| Status | Meaning |
|---|---|
| `400` | Invalid request or validation failure. |
| `401` | Missing/invalid token. |
| `403` | Role, ownership, or session access denied. |
| `404` | Resource not found. |
| `409` | Claim or state conflict. |
| `429` | Rate limit exceeded. |
| `503` | Chat/RAG/storage/dependency temporarily unavailable. |

## Implementation notes

- Backend routes are registered in `apps/backend/app/api/v1/router.py` and `apps/backend/app/main.py`.
- AI worker routes are registered in `apps/ai-worker/src/main.py`.
- Internal backend callbacks require `X-API-Key` when `BACKEND_API_KEY` is configured. Production requires a strong `BACKEND_API_KEY` at startup.
- AI Worker callback requests use `BACKEND_INTERNAL_API_URL` and `BACKEND_INTERNAL_API_TOKEN`; production AI Worker startup fails if those values are missing.
- Scan uploads with a sample file dispatch `ai_worker.verify_document` with the uploaded file key and sample file key; scan uploads without a sample file are saved as `PENDING_REVIEW_MANUAL` for staff handling instead of failing submission.
- Document AI callbacks are idempotent: only `PENDING_AI` documents are updated; duplicate callbacks acknowledge the current state without overwriting results. Callback payloads may include `event_id` for traceability.
- Sample-file callbacks can mark a sample as `READY` when the original sample file URL is confirmed usable, even if `sample_markdown` is empty.
- Use generated OpenAPI as the runtime contract, but verify chat agent schemas because router return fields and schema class fields currently show drift.

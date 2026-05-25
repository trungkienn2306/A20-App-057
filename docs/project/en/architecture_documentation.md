# Architecture Documentation

## System overview

The repository is a monorepo for an academic document workflow platform with three runtime applications and shared infrastructure.

```mermaid
flowchart LR
    Student[Student Browser] --> Frontend[Next.js Frontend]
    Staff[Staff/Admin Browser] --> Frontend
    Frontend --> Backend[FastAPI Backend]
    Frontend --> AIWorker[AI Worker API]
    Backend --> Postgres[(PostgreSQL)]
    Backend --> Redis[(Redis cache / queue)]
    Backend --> MinIO[(MinIO/S3)]
    Redis --> AICelery[AI Worker Celery]
    AIWorker --> Postgres
    AIWorker --> Redis
    AIWorker --> Neo4j[(Neo4j)]
    AIWorker --> LLM[LLM Provider]
    AIWorker --> Jina[Jina Rerank]
    AICelery --> Backend
    AICelery --> MinIO
    AICelery --> LLM
```

## Applications

| Path | Runtime | Responsibility |
|---|---|---|
| `apps/frontend` | Next.js 15, React 19, TypeScript | Role-based UI for student, staff, approver, admin, and chat widgets. |
| `apps/backend` | FastAPI, SQLModel, async SQLAlchemy | Auth, document workflow, admin CRUD, notifications, storage, integrations. |
| `apps/ai-worker` | FastAPI, Celery, LangChain/LangGraph-style agents, Neo4j RAG | One logical AI Worker service with API chat/RAG, OCR/sample job commands, and audit persistence consumer boundaries. |
| `packages/*` | Package stubs | Migrations, generated OpenAPI, shared schema placeholders. |

## Frontend architecture

### Route groups

| Route | Purpose |
|---|---|
| `/login` | Login form and role-based redirect. |
| `/student/documents` | Student document list, filters, status counts. |
| `/student/documents/[id]` | Student detail page with status, AI analysis, routing history, resubmit CTA. |
| `/student/upload` | File upload flow. |
| `/student/e-forms/[docTypeId]` | Dynamic e-form submission/resubmission. |
| `/student/chatbot` | Full-page student chatbot with WebSocket streaming and form actions. |
| `/staff/dashboard` | Department queue grouped by document type. |
| `/staff/documents/[id]` | Review workspace and workflow actions. |
| `/staff/review` | Processed document audit/history view. |
| `/admin/dashboard` | System stats and quick user management. |
| `/admin/users` | User CRUD and status/role management. |
| `/admin/departments` | Department CRUD. |
| `/admin/document-types` | Document type CRUD, workflow builder, form builder entry. |
| `/admin/document-types/[id]/form-builder` | Dynamic schema editor and preview. |

### Frontend state and API access

- Auth context is stored in `sessionStorage`.
- `apiClient` injects `Authorization` and `X-Request-ID`, refreshes tokens on `401`, and clears auth on refresh failure.
- Admin, staff, and student route layouts provide client-side role guards for UX; backend dependencies remain the source of authorization.
- React Query is used for server state through the root `QueryProvider`, which centralizes retry/stale-time policy and toast rendering.
- Zustand is used for admin chat state, including session lifecycle, streaming updates, retry state, and pending confirmation payloads.
- Dynamic upload and e-form screens reuse `normalizeFieldsFromDocType()` plus `buildZodSchema()` so both modern `form_schema` and legacy `required_fields` document definitions flow through one validation path.
- Chat widgets use WebSocket when available and REST fallback where implemented.
- A global route transition indicator gives immediate feedback during client-side navigation.

### Applied design patterns

| Pattern | Where | How it is applied |
|---|---|---|
| Application factory | `apps/backend/app/main.py`, `apps/ai-worker/src/main.py` | Both FastAPI services bootstrap middleware, routes, lifecycle hooks, and health/readiness checks through `create_app()`. |
| Provider composition | `apps/frontend/src/app/layout.tsx`, `apps/frontend/src/providers/QueryProvider.tsx` | The frontend root layout composes shared providers, route-transition UX, and the global chat launcher once at the app shell. |
| Layered service architecture | `apps/backend/app/api/v1`, `app/services`, `app/integrations`, `app/middleware` | Routes stay thin while services, adapters, and middleware own workflow, storage, integration, and cross-cutting concerns. |
| Adapter + cache-aside integration | `apps/backend/app/integrations/factory.py`, `app/integrations/service.py` | External SIS/HRM/SMS access is selected through adapters and wrapped with Redis-backed cache-aside orchestration. |
| Client service boundary | `apps/frontend/src/services/*`, `apps/frontend/src/lib/api-client.ts` | UI components call typed service modules instead of embedding raw HTTP details in pages/components. |
| Human-in-the-loop confirmation | `apps/ai-worker/src/agents/admin_agent/router.py`, `apps/frontend/src/services/adminChat.ts`, `apps/frontend/src/store/adminChatStore.ts` | Admin write actions pause with `confirmation_payload` and resume only through dedicated confirm APIs or WebSocket confirmation frames. |
| Async worker split | `apps/backend/app/services/queue_service.py`, `apps/ai-worker/src/main.py` | Backend enqueues document/sample jobs to Redis while the AI Worker API serves chat/RAG and Celery workers consume side-effecting background jobs. |
| Shared dynamic form validation | `apps/frontend/src/lib/form-schema.ts`, `apps/backend/app/services/form_validator_service.py` | Dynamic form definitions are validated at both UI and backend boundaries rather than trusting client-submitted payloads. |

## Backend architecture

### Layers

| Layer | Path | Responsibility |
|---|---|---|
| API routes | `app/api/v1` | Thin HTTP handlers, dependency injection, status mapping. |
| Schemas | `app/schemas` | Pydantic request/response DTOs. |
| Services | `app/services` | Business rules, workflow, storage, notifications, auth guards. |
| Models | `app/models` | SQLModel database models. |
| Integrations | `app/integrations` | SIS/HRM/SMS adapter boundary and cache-aside orchestration. |
| Core | `app/core` | Config, DB, security, logging. |
| Middleware | `app/middleware` | Correlation ID, security headers, and global error handling. |

### Backend flows

#### Login

1. Frontend posts credentials to `/api/v1/auth/login`.
2. `auth_service` verifies password and user status.
3. Backend returns access/refresh tokens and user role context.
4. Frontend stores tokens in `sessionStorage` and redirects by role.

#### Student file submission

1. Student selects document type and file.
2. Frontend posts multipart payload to `/api/v1/documents/upload`.
3. Backend validates that the document type is active, workflow-configured, and compatible with file submission before checking file constraints.
4. Storage service uploads to S3/MinIO.
5. Backend creates `documents` row with initial workflow status and SLA.
6. If the document type has a sample file, backend dispatches AI verification with the uploaded file and sample file keys.
7. If no sample file is ready, backend saves the document as `PENDING_REVIEW_MANUAL` so staff can process it without AI verification.
8. AI worker preprocesses both the uploaded document and the stored sample file, compares them directly with vision-model verification, and updates analysis through an internal API-key callback; duplicate callbacks do not overwrite already-routed documents.

#### Student e-form submission

1. Frontend loads schema from `/api/v1/documents/e-form/schema/{doc_type_id}` or public document type detail for an active, workflow-configured document type.
2. Form is rendered dynamically and validated client-side.
3. Frontend posts `multipart/form-data` to `/api/v1/documents/e-form`; schema `FILE_UPLOAD` fields use parts named `file__{field_id}`.
4. Backend revalidates that the document type is active, workflow-configured, and compatible with e-form submission.
5. Backend stores file-field URLs only after uploading those multipart files, ignores client-supplied file URLs in JSON `form_data`, validates required fields, and creates/updates the document record.

#### Staff review

1. Staff dashboard calls `/api/v1/documents/grouped`.
2. Staff claims a document to obtain review lock.
3. Staff opens detail view and performs workflow action.
4. `fsm_service` validates state/action, writes an immutable `approvals` row, updates document status/step/department, and sends notifications. `PENDING_AI` documents remain blocked for normal workflow progression, but staff, approver, and admin users in scope can reject them with a comment.

## AI worker architecture

### Runtime footprint

`apps/ai-worker` remains one logical service/image. It can run three commands from the same codebase: API (`uvicorn src.main:app`), document verify/sample jobs (`celery -A src.worker:app worker`), and audit persistence (`python -m src.workers.audit_consumer`). Production runs the API and Celery worker as separate Compose services (`ai-worker` and `ai-worker-celery`) so queued document verification and sample-template processing are consumed independently from chat/RAG HTTP traffic. The FastAPI app exposes `/healthz`, `/readyz`, and `/metrics`; readiness checks runtime config, Redis, and backend reachability.

The current document-verification flow preprocesses both upload and sample PDF/image files, then sends the page images to OpenAI `gpt-5` for direct form-template and completeness comparison. Signature checks compare visible ink around detected signature anchors, including the area above the label. If a transient OpenAI/network error occurs after PDF text precheck is available, the worker returns a non-accepted text-layer fallback without making signature decisions from image heuristics alone. The worker no longer requires sample markdown to decide acceptance.

### Student agent

- Mounted at `/api/v1/student-chat`.
- Requires student JWT role.
- Runs input guardrails before invoking the agent and output guardrails before returning, streaming, or persisting assistant text.
- Restricts answers to student document-workflow topics, including academic appeal workflows such as exam-score complaints or grade review requests, and refuses off-topic politics/current events, territorial disputes, math, programming, medical/legal/financial advice, entertainment, and general knowledge prompts.
- Uses deterministic heuristic input checks plus lazy-loaded NeMo Guardrails for richer input moderation.
- Uses parameterized read tools scoped by `student_id`.
- Can request dynamic form display through a human-in-the-loop form action.
- Persists sessions/messages in PostgreSQL chat tables and supports WebSocket streaming.
- Uses Redis best-effort metadata caching for public document type lists, workflow descriptions, form schema payloads, and department-name lookups; student-owned documents and final LLM answers are not cached.
- LLM calls use bounded provider timeout/retry settings, and only whitelisted read-only tools are retried on transient failures; form-submission actions are not retried by the agent runtime.

### Admin/staff agent

- Mounted at `/api/v1/admin-chat`.
- Requires staff/approver/admin role.
- Staff/approver run through the shared admin-agent factory with scoped read tools for queue, document detail, workload, SLA, and search; their department scope is bound server-side.
- Admin additionally receives guarded generic SQL read tools and write tools for department, document type, workflow, and role management.
- Generic SQL tools are read-only, block known stale schema references before database execution, and return sanitized `TOOL_STEP_FAILED` context so the agent can repair the next tool step.
- Write actions require confirmation before execution and use named write tools rather than generic SQL.
- Shares Redis best-effort metadata cache entries with the student agent for document-type workflow descriptions and department-name lookup results.
- LLM calls use bounded provider timeout/retry settings, and only whitelisted read-only tools are retried on transient failures; admin write tools remain human-confirmed and are not retried automatically.

### RAG service

- Mounted under prefix `/api/v1/rag`; the query endpoint is `POST /query`.
- Embeds query, runs hybrid retrieval over Neo4j chunks, optionally retrieves graph evidence from semantic and lexical entity matches, reranks chunks with Jina, packs context, and generates Vietnamese answers with citations.
- Uses text evidence and one-hop graph evidence as separate lanes before answer generation.

## Data stores

| Store | Used by | Purpose |
|---|---|---|
| PostgreSQL | Backend, AI worker | Users, departments, document types, documents, approvals, notifications, chat sessions/messages/audit logs. |
| Redis | Backend/AI worker | Rate limiting, cache, runtime coordination, chatbot metadata cache entries, and the `chat:audit:events` stream for chatbot audit events. |
| MinIO/S3 | Backend | Uploaded files, sample documents, presigned URLs. |
| Neo4j | AI worker RAG | Document chunks, chunk/entity embeddings, entities, relationships, graph evidence. |

## Security architecture

- JWT secret validation rejects insecure production configuration and can enforce issuer/audience when configured.
- AI Worker production startup requires `BACKEND_INTERNAL_API_URL`, `BACKEND_INTERNAL_API_TOKEN`, `REDIS_URL`, the active `LLM_PROVIDER` API key, and non-default S3 credentials.
- Production startup requires a strong `BACKEND_API_KEY` for internal callbacks.
- Backend role dependencies protect admin/staff/student APIs.
- `auth_guard` centralizes document access and workflow action checks.
- Student agent tools use parameterized SQL and explicit student row filtering.
- Admin generic SQL tools are guarded as read-only with a canonical schema contract for agent-generated queries.
- Admin write tools validate allowed fields and use bound parameters.
- Internal callbacks use backend API key headers and fail closed unless `ALLOW_INSECURE_INTERNAL_CALLBACKS=true` is explicitly set outside production.
- Backend responses include security headers, and request correlation IDs are sanitized before being logged or echoed.
- Production login rate limiting depends on Redis and fails closed if Redis is unavailable.
- Frontend stores auth data in `sessionStorage` and handles unauthorized events globally.

## Observability

- Backend adds sanitized correlation IDs, liveness at `/api/health`, and dependency readiness at `/api/ready`.
- RAG uses trace spans for embed, hybrid search, rerank, context packing, and answer generation.
- Student and admin/staff agent Langfuse traces use deterministic trace IDs derived from the chat thread so all turns in one chat session are grouped under the same trace/thread; student document-list fast-path responses emit direct traces because they bypass LangChain callbacks.
- Student and admin/staff chat runtimes enqueue sanitized audit events to Redis Stream `chat:audit:events`; the audit consumer persists them idempotently into PostgreSQL `chat_audit_logs` after DB commit.
- RAG metadata includes retrieval count, rerank status, graph status, and model/cost metadata where configured.

## Deployment dependencies

The checked-in `docker-compose.yml` is the local/development baseline. `docker-compose.prod.yml` implements the production topology documented in [deployment_topology.md](deployment_topology.md): Caddy is the only public port publisher, the migration runner gates backend startup, Loki/Grafana provide platform observability, Promtail ships Docker JSON logs without mounting the Docker socket, backup services cover database dumps and stateful volume artifacts, internal service-to-service traffic uses private Docker networks by Compose service name, and AI verification workers use a dedicated egress network for outbound LLM calls.

| Dependency | Local/default role |
|---|---|
| PostgreSQL | Docker Compose PostgreSQL 15 for application data. |
| Redis | Docker Compose Redis 7 for cache, rate limiting, coordination, and streams. |
| MinIO | Docker Compose S3-compatible storage for uploaded documents and Langfuse objects. |
| Neo4j | Required for RAG retrieval/indexing. |
| Frontend image / service | `docker-compose.yml` defines `frontend` built from `apps/frontend/Dockerfile`; multi-stage Next.js standalone image, requires `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_STUDENT_CHAT_WS_URL` build args, exposes port 3000 locally, and depends on backend startup health. |
| Backend image / service | `docker-compose.yml` defines `backend` built from `apps/backend/Dockerfile`; multi-stage Python image using `requirements-prod.txt`, exposes port 8000 locally, has HTTP healthcheck on `/api/health`, and requires `JWT_SECRET_KEY` plus `BACKEND_API_KEY` at compose runtime. |
| AI worker image / services | `docker-compose.yml` defines `ai-worker` built from `apps/ai-worker/Dockerfile`; production also runs `ai-worker-celery` from the same image for Celery tasks. The API service exposes port 8001 locally, starts after backend/PostgreSQL/Redis/MinIO/Neo4j health checks, and requires `JWT_SECRET_KEY`, `BACKEND_API_KEY`, and `NEO4J_PASSWORD` at compose runtime. |
| Langfuse stack | `langfuse-web`, `langfuse-worker`, Langfuse PostgreSQL, and ClickHouse provide LLM observability. |
| Production edge | Caddy is the selected production reverse proxy/TLS edge and should be the only public port publisher. |
| Production migration | `migration-runner` runs application migrations before backend/AI worker traffic starts. |
| Production platform observability | Loki and Grafana are configured for centralized logs and dashboards; Grafana remains private ops access only, and Promtail reads Docker JSON logs from container log files. |
| Production backups | `backup-dry-run` validates backup scope, and profile-gated `backup` creates PostgreSQL dumps, archives MinIO/Neo4j/ClickHouse/Loki/Caddy/Grafana state, compresses the result, and uploads it with Restic. |
| Secret management | Not decided yet; production deployment is blocked until secret storage, injection, rotation, revocation, auditability, and startup validation are selected; `.env.prod.example` plus `scripts/generate_prod_env_secrets.py` is only a Compose bootstrap aid. |
| LLM provider | Configured by `ANSWER_*`, `INGEST_*`, or `LLM_*` env vars. |
| Jina rerank | Optional; skipped/degraded when key or network is unavailable. |

Docker Compose reads shared runtime values from the repository root `.env` for local development and from a private `--env-file` such as `.env.prod` for production validation/deployment. Service-local `.env` files are only for running backend or AI worker processes outside Compose. `.env` and `.env.prod` are not the final production secret-management design.

## Known architecture gaps

- Client-side route guards improve UX but are not a substitute for backend authorization.
- Chat agent schema definitions and router response fields should be synchronized.
- RAG graph evidence is not currently exposed as first-class API citations.

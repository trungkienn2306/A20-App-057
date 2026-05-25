# Academic Document Workflow Management

A20-App-057 is a full-stack academic document workflow platform for students, staff, approvers, and administrators. It supports online document submission, dynamic e-forms, workflow review, notifications, and AI-assisted document support.

| Item | Value |
|---|---|
| Production URL | https://a20-app-057.io.vn/ |
| Frontend | Next.js 15, React 19, TypeScript, Tailwind CSS |
| Backend | FastAPI, SQLModel, async SQLAlchemy, PostgreSQL |
| AI worker | FastAPI, Celery, chat agents, RAG, document verification |
| Infrastructure | Docker Compose, PostgreSQL, Redis, MinIO/S3, Neo4j |

## Repository checklist

This repository includes the required project materials for review:

| Requirement | Location |
|---|---|
| Source code | [`apps/frontend`](./apps/frontend), [`apps/backend`](./apps/backend), [`apps/ai-worker`](./apps/ai-worker), [`packages`](./packages) |
| Operations  | [`ops`](./ops) |
| Root README | [`README.md`](./README.md) |
| Journal | [`JOURNAL.md`](./JOURNAL.md) |
| Worklog | [`WORKLOG.md`](./WORKLOG.md) |
| Research brief | [`docs/01-requirements/01-Research-Brief.md`](./docs/01-requirements/01-Research-Brief.md) |
| Architecture | [`docs/project/en/architecture_documentation.md`](./docs/project/en/architecture_documentation.md), [`docs/project/vi/architecture_documentation.md`](./docs/project/vi/architecture_documentation.md) |
| API documentation | [`docs/project/en/api_documentation.md`](./docs/project/en/api_documentation.md), [`docs/project/vi/api_documentation.md`](./docs/project/vi/api_documentation.md) |
| Run guide | [`docs/project/vi/how_to_run_project.md`](./docs/project/vi/how_to_run_project.md) |
| Product documentation | [`docs/project/en/prd.md`](./docs/project/en/prd.md), [`docs/project/vi/prd.md`](./docs/project/vi/prd.md) |
| Database schema | [`docs/project/en/database_schema.md`](./docs/project/en/database_schema.md), [`docs/project/vi/database_schema.md`](./docs/project/vi/database_schema.md) |

## Core features

- Role-based authentication for student, staff, approver, and admin users.
- Student file upload and dynamic e-form submission/resubmission.
- Staff and approver queues with claim locking, review actions, SLA context, and audit history.
- Admin management for users, departments, document types, workflow definitions, and form schemas.
- Notifications for document status changes and queue events.
- Student chatbot for document/process questions and supported form actions.
- Admin/staff chatbot for operational lookup and confirmed admin write actions.
- RAG retrieval over Neo4j chunks, embeddings, entities, and relationships.
- AI document verification comparing uploaded documents with configured sample files.

## System architecture

```mermaid
flowchart LR
    User[Student / Staff / Admin] --> Frontend[Next.js Frontend]
    Frontend --> Backend[FastAPI Backend API]
    Frontend --> AIWorker[AI Worker API]
    Backend --> Postgres[(PostgreSQL)]
    Backend --> MinIO[(MinIO / S3)]
    Backend --> Redis[(Redis cache / queue)]
    Redis --> AICelery[AI Worker Celery]
    AIWorker --> Postgres
    AIWorker --> Redis
    AIWorker --> Neo4j[(Neo4j RAG)]
    AIWorker --> LLM[LLM Provider]
    AIWorker --> Jina[Jina Rerank]
    AICelery --> Backend
    AICelery --> MinIO
    AICelery --> LLM
```

Main data flow:

1. Users access the role-based UI through the frontend.
2. The frontend calls backend APIs for authentication, document workflow, admin CRUD, storage, and notifications.
3. The backend stores relational workflow data in PostgreSQL, runtime state in Redis, and uploaded files in MinIO/S3.
4. The AI worker API handles chat/RAG requests while `ai-worker-celery` consumes Redis-backed document verification and sample-processing jobs.
5. Internal callbacks update backend document analysis and workflow status after AI processing.

See the full architecture docs:

- [English architecture documentation](./docs/project/en/architecture_documentation.md)
- [Vietnamese architecture documentation](./docs/project/vi/architecture_documentation.md)
- [Deployment topology](./docs/project/en/deployment_topology.md)

### Production topology

The project is currently deployed at https://a20-app-057.io.vn/.

Production uses Cloudflare DNS/Tunnel in front of a VPS origin, Caddy for origin routing, private Docker networks for internal services, migration/bootstrap jobs before app startup, observability services, and backup jobs.

```mermaid
flowchart TB
    subgraph internet[Internet]
        users[Students / Staff / Admins]
    end

    subgraph publicEdge[Public edge]
        dns[Cloudflare DNS\nproxied hostnames]
        tunnel[Cloudflare Tunnel\ncloudflared service]
    end

    subgraph vpsOrigin[VPS origin]
        caddy[Caddy\nHTTP origin reverse proxy\nhost :80/:443]
    end

    subgraph privateOps[Private ops access]
        opsAccess[VPN / IP allowlist / SSO]
        opsRoutes[Ops-only routes through Caddy]
    end

    subgraph appRuntime[Application runtime]
        frontend[frontend\nNext.js UI\ninternal :3000]
        backend[backend\nFastAPI API\ninternal :8000]
        aiWorker[ai-worker\nChat / RAG / callbacks\ninternal :8001]
        aiWorkerCelery[ai-worker-celery\nDocument verification and sample jobs]
        migrationRunner[migration-runner\nAlembic one-shot job]
        minioBootstrap[minio-bootstrap\nS3 buckets, users, policies]
    end

    subgraph appData[Application data plane]
        postgres[(postgres\nApplication PostgreSQL)]
        redis[(redis\nCache, rate limit, streams)]
        minio[(minio\nS3-compatible object storage)]
        neo4j[(neo4j\nRAG graph store)]
    end

    subgraph llmObs[LLM observability]
        langfuseWeb[langfuse-web\nadmin-only UI/API]
        langfuseWorker[langfuse-worker]
        langfuseDb[(langfuse-db\nLangfuse PostgreSQL)]
        clickhouse[(clickhouse\nLangfuse analytics)]
    end

    subgraph platformObs[Platform observability]
        logCollector[Log collector\nPromtail / Alloy / Docker logging driver]
        loki[(loki\nLog storage)]
        grafana[grafana\nadmin-only dashboards]
    end

    subgraph backupPlane[Backup plane]
        backupJobs[backup jobs\nscheduled internal tasks]
        backupTarget[(encrypted off-host backup target)]
    end

    subgraph external[External providers]
        llm[LLM provider]
        jina[Jina rerank]
    end

    users --> dns --> tunnel --> caddy
    caddy --> frontend
    caddy --> backend
    caddy --> aiWorker

    opsAccess --> opsRoutes
    opsRoutes --> grafana
    opsRoutes --> langfuseWeb
    opsRoutes --> minio

    frontend --> backend
    frontend --> aiWorker

    migrationRunner --> postgres
    minioBootstrap --> minio
    backend --> postgres
    backend --> redis
    minioBootstrap -. gates startup .-> backend
    minioBootstrap -. gates startup .-> aiWorker
    minioBootstrap -. gates startup .-> langfuseWeb
    minioBootstrap -. gates startup .-> langfuseWorker
    backend --> minio

    aiWorker --> backend
    aiWorker --> postgres
    aiWorker --> redis
    aiWorker --> minio
    aiWorker --> neo4j
    aiWorker --> langfuseWeb
    aiWorker --> llm
    aiWorker --> jina
    aiWorkerCelery --> backend
    aiWorkerCelery --> redis
    aiWorkerCelery --> minio
    aiWorkerCelery --> llm

    langfuseWeb --> langfuseWorker
    langfuseWeb --> langfuseDb
    langfuseWeb --> clickhouse
    langfuseWeb --> redis
    langfuseWeb --> minio
    langfuseWorker --> langfuseDb
    langfuseWorker --> clickhouse
    langfuseWorker --> redis
    langfuseWorker --> minio

    logCollector --> loki
    caddy -. logs .-> logCollector
    frontend -. logs .-> logCollector
    backend -. logs .-> logCollector
    aiWorker -. logs .-> logCollector
    migrationRunner -. logs .-> logCollector
    langfuseWeb -. logs .-> logCollector
    langfuseWorker -. logs .-> logCollector
    grafana --> loki

    backupJobs --> postgres
    backupJobs --> minio
    backupJobs --> neo4j
    backupJobs --> langfuseDb
    backupJobs --> clickhouse
    backupJobs --> loki
    backupJobs --> backupTarget
```

## Applications

| Path | Purpose |
|---|---|
| `apps/frontend/` | Next.js frontend for student, staff, approver, admin, and chatbot workflows. |
| `apps/backend/` | FastAPI backend for auth, document workflow, admin CRUD, storage, notifications, and integrations. |
| `apps/ai-worker/` | FastAPI AI worker for chat agents, RAG retrieval, document verification, Celery jobs, and audit persistence. |
| `packages/db-migrations/` | Migration package stub. |
| `packages/openapi-gen/` | OpenAPI generation package stub. |
| `packages/shared-schema/` | Shared schema package stub. |
| `docs/project/` | Project documentation in English and Vietnamese. |

## Quick start

### Prerequisites

- Python 3.12
- Node.js 20+
- Docker Desktop / Docker Compose
- Git

### 1. Install repository hooks

```bash
bash scripts/setup_hooks.sh
```

### 2. Configure environment files

```bash
cp apps/backend/.env.example apps/backend/.env
cp apps/ai-worker/.env.example apps/ai-worker/.env
cp apps/frontend/.env.local.example apps/frontend/.env.local
```

Set at least these values before running the whole stack:

| File | Important values |
|---|---|
| `apps/backend/.env` | `DATABASE_URL=postgresql+asyncpg://admin:admin_password@localhost:5432/ai20k_db`, `REDIS_URL=redis://localhost:6379/0`, `JWT_SECRET_KEY`, `BACKEND_API_KEY`, `CORS_ORIGINS` |
| `apps/ai-worker/.env` | `DATABASE_URL=postgresql+asyncpg://admin:admin_password@localhost:5432/ai20k_db` for quick local runs or a provisioned `chatbot_reader` URL, `REDIS_URL`, `BACKEND_INTERNAL_API_URL`, `BACKEND_INTERNAL_API_TOKEN`, `JWT_SECRET_KEY`, `OPENAI_API_KEY` or selected LLM key, `NEO4J_PASSWORD` |
| `apps/frontend/.env.local` | `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` |

For local development, the backend and AI worker JWT/internal callback secrets must match where documented in the example files.

### 3. Run everything with Docker Compose

For the fastest local startup, set the required root environment values and run the app services with Compose:

PowerShell:

```powershell
$env:JWT_SECRET_KEY="development-jwt-secret-key-min-32-chars"
$env:BACKEND_API_KEY="development-internal-callback-key-min-32-chars"
$env:NEO4J_PASSWORD="development_graph_password"
docker-compose up -d --build postgres redis minio neo4j backend ai-worker frontend
```

Bash:

```bash
export JWT_SECRET_KEY=development-jwt-secret-key-min-32-chars
export BACKEND_API_KEY=development-internal-callback-key-min-32-chars
export NEO4J_PASSWORD=development_graph_password
docker-compose up -d --build postgres redis minio neo4j backend ai-worker frontend
```

Check service status:

```bash
docker-compose ps
```

Useful local service URLs:

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Backend API docs | http://localhost:8000/api/docs |
| AI worker health | http://localhost:8001/healthz |
| MinIO console | http://localhost:9001 |
| Neo4j browser | http://localhost:7474 |

### 4. Manual local run

Use this mode when you want hot reload for backend, frontend, or AI worker while keeping only shared infrastructure in Docker.

Start infrastructure only:

```bash
docker-compose up -d postgres redis minio neo4j
```

### 5. Run backend

PowerShell:

```powershell
cd apps/backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Bash:

```bash
cd apps/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 6. Run frontend

```bash
cd apps/frontend
npm install
npm run dev
```

### 7. Run AI worker API

PowerShell:

```powershell
cd apps/ai-worker
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn src.main:app --reload --host 0.0.0.0 --port 8001
```

Bash:

```bash
cd apps/ai-worker
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload --host 0.0.0.0 --port 8001
```

### 8. Run Celery worker when testing document verification

PowerShell:

```powershell
cd apps/ai-worker
.venv\Scripts\Activate.ps1
celery -A src.worker worker --loglevel=info -P solo
```

Bash:

```bash
cd apps/ai-worker
source .venv/bin/activate
celery -A src.worker worker --loglevel=info
```

## Common checks

PowerShell:

```powershell
cd apps/backend; .venv\Scripts\python -m pytest
cd ..\frontend; npm run lint; npm run type-check; npm test
cd ..\ai-worker; .venv\Scripts\python -m pytest
```

Bash:

```bash
cd apps/backend && .venv/bin/python -m pytest
cd ../frontend && npm run lint && npm run type-check && npm test
cd ../ai-worker && .venv/bin/python -m pytest
```

## Product usage guide

| Role | Main paths | Typical actions |
|---|---|---|
| Student | `/student/documents`, `/student/upload`, `/student/e-forms/[docTypeId]`, `/student/chatbot` | Submit documents, complete e-forms, track statuses, ask workflow questions. |
| Staff | `/staff/dashboard`, `/staff/documents/[id]`, `/staff/review` | Review queue, claim documents, approve/reject/route documents, inspect history. |
| Approver | Staff review paths | Perform approval actions according to workflow step and department scope. |
| Admin | `/admin/dashboard`, `/admin/users`, `/admin/departments`, `/admin/document-types` | Manage users, departments, document types, workflows, form schemas, and system stats. |

## Project documentation

### English

- [Research Brief](./docs/01-requirements/01-Research-Brief.md)
- [PRD](./docs/project/en/prd.md)
- [API Documentation](./docs/project/en/api_documentation.md)
- [Architecture Documentation](./docs/project/en/architecture_documentation.md)
- [Deployment Topology](./docs/project/en/deployment_topology.md)
- [Database Schema](./docs/project/en/database_schema.md)
- [Student Agent](./docs/project/en/student_agent.md)
- [Admin Agent](./docs/project/en/admin_agent.md)
- [RAG](./docs/project/en/rag.md)
- [AI Worker Runbook](./docs/project/en/ai_worker_runbook.md)
- [Document Template Matching and Vision Pipeline](./docs/project/en/document_template_matching_and_vision_pipeline.md)

### Tiếng Việt

- [PRD](./docs/project/vi/prd.md)
- [Tài liệu API](./docs/project/vi/api_documentation.md)
- [Tài liệu kiến trúc](./docs/project/vi/architecture_documentation.md)
- [Lược đồ cơ sở dữ liệu](./docs/project/vi/database_schema.md)
- [Hướng dẫn chạy project](./docs/project/vi/how_to_run_project.md)
- [Student Agent](./docs/project/vi/student_agent.md)
- [Admin Agent](./docs/project/vi/admin_agent.md)
- [RAG](./docs/project/vi/rag.md)
- [So khớp tài liệu mẫu và pipeline vision](./docs/project/vi/document_template_matching_and_vision_pipeline.md)

## Deployment

For full production topology details, see [docs/project/en/deployment_topology.md](./docs/project/en/deployment_topology.md).

# CLAUDE.md

Guidance for Claude Code in this repository. Treat the project as production-shaped. Keep responses concise and use tables when helpful. Always use .venv to run or install dependencies.

## Session Completion Requirement

If a session changes code or code-adjacent config, invoke `project-docs-maintenance` before the final response.

## Behavioral Guidelines

These rules reduce common LLM coding mistakes and bias toward caution over speed. Use judgment for trivial tasks.

| Rule | Apply it this way |
|---|---|
| Think before coding | State assumptions, surface tradeoffs, ask when unclear, and do not pick silently between valid interpretations. |
| Simplicity first | Write the minimum code that solves the request; no speculative features, abstractions, flexibility, or impossible-case handling. |
| Surgical changes | Touch only required lines, match existing style, avoid adjacent cleanup, and mention unrelated dead code instead of deleting it. |
| Clean own mess | Remove imports, variables, or functions made unused by your change; do not remove pre-existing dead code unless asked. |
| Goal-driven execution | Turn work into verifiable goals and loop until checks pass. |

For multi-step tasks, state a brief plan:

```text
1. [Step] -> verify: [check]
2. [Step] -> verify: [check]
3. [Step] -> verify: [check]
```

## Agent and PR Rules

| Topic | Rule |
|---|---|
| Prompt logging | Supported AI prompts are auto-logged by hooks; do not manually update `PROMPT_LOG.md`. |
| Logs | `.ai-log/session.jsonl`; submitted automatically on `git push`. |
| Gitignored logs | Do not commit `.ai-log/*.jsonl`. |
| PR setup | Do not create a PR until `bash scripts/setup_hooks.sh` has been run. |
| PR body | Include `## Summary` and `## Changes` with changed files. |
| Backend venv | Use `.venv` in `apps/backend/`. |
| AI worker venv | Use `.venv` in `apps/ai-worker/`. |

### Supported AI Tool Hook Configs

| Claude Code | `.claude/settings.json` |

### One-Time Setup

```bash
bash scripts/setup_hooks.sh
cp .env.example .env
```

### PR Description Template

```markdown
## Summary
<description of changes>

## Changes
- <list of changed files>
```

### AI Logging Setup

| Item | Value |
|---|---|
| Hook | `.claude/settings.local.json` -> `UserPromptSubmit` -> `python scripts/log_hook.py` |
| Local log | `.ai-log/session.jsonl` |
| Server env | `AI_LOG_SERVER` in `.env` |
| Payload | `{"entries": [<entry>]}` |
| Wrapper | `scripts/log_hook.py` handles the `entries` wrapper |

## Project Overview

Academic Document Workflow Management: a monorepo full-stack app with AI-powered document processing.

## Project Documentation

Use these English docs for project-level context:

| Document | Link |
|---|---|
| PRD | [docs/project/en/prd.md](docs/project/en/prd.md) |
| API documentation | [docs/project/en/api_documentation.md](docs/project/en/api_documentation.md) |
| Architecture documentation | [docs/project/en/architecture_documentation.md](docs/project/en/architecture_documentation.md) |
| Deployment topology | [docs/project/en/deployment_topology.md](docs/project/en/deployment_topology.md) |
| Database schema | [docs/project/en/database_schema.md](docs/project/en/database_schema.md) |
| Student agent | [docs/project/en/student_agent.md](docs/project/en/student_agent.md) |
| Admin agent | [docs/project/en/admin_agent.md](docs/project/en/admin_agent.md) |
| RAG | [docs/project/en/rag.md](docs/project/en/rag.md) |

| Path | Purpose |
|---|---|
| `apps/frontend/` | Next.js 15 + React 19 + TypeScript |
| `apps/backend/` | FastAPI + SQLModel + asyncpg + PostgreSQL |
| `apps/ai-worker/` | FastAPI AI worker for chat, RAG, callbacks, and worker commands |
| `packages/db-migrations/` | Migration package stub |
| `packages/openapi-gen/` | OpenAPI generation package stub |
| `packages/shared-schema/` | Shared schema package stub |
| `scripts/` | Setup and seed utilities |
| `docker-compose.yml` | Local/dev stack; production topology adds Caddy, migration runner, Loki, Grafana, backups, and private-only internal ports per deployment docs |

## Development Commands

### Infrastructure

```bash
docker-compose up -d
docker-compose down
```

### Backend: `apps/backend/`

```bash
cd apps/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
alembic upgrade head
alembic revision --autogenerate -m "description"
alembic downgrade -1
pytest
pytest tests/unit/
pytest tests/integration/
pytest -k "test_name"
pytest --cov=app --cov-report=html
```

API docs: `http://localhost:8000/api/docs`.

### Frontend: `apps/frontend/`

```bash
cd apps/frontend
npm install
npm run dev
npm run build && npm start
npm run lint
npm run type-check
npm test
npm run test:coverage
npm run test:e2e
npm run test:e2e:ui
```

Frontend runs at `http://localhost:3000`.

## Architecture

### Backend

FastAPI factory pattern via `create_app()` in `app/main.py`, using layered architecture.

| Layer | Purpose |
|---|---|
| `api/v1/` | Thin route handlers delegating to services |
| `services/` | Business logic: document FSM, storage, notifications |
| `models/` | SQLModel database models |
| `schemas/` | Pydantic request/response schemas |
| `core/` | Config, security, DB session, logging |
| `middleware/` | Correlation ID and global error handler |
| `exceptions/base.py` | Custom `AppException` |

Backend patterns: async SQLAlchemy + asyncpg, JWT HS256 auth, roles `admin`/`staff`/`student`, FastAPI `Depends()`, and in-memory SQLite with aiosqlite for tests.

### Frontend

Next.js 15 App Router with React Query + Axios for client-side data.

| Path | Purpose |
|---|---|
| `src/app/` | App Router pages |
| `src/components/` | Radix UI + Tailwind component library |
| `src/services/` | Axios API client functions |
| `src/types/` | TypeScript types shared with backend schemas |

Frontend patterns: Zustand for client state, React Hook Form + Zod for form validation.

### Roles and Storage

| Area | Details |
|---|---|
| Admin | `/admin/*` departments, users, document types, stats |
| Staff | `/staff/*` document review workflow |
| Student | `/student/*` document submission |
| Storage | MinIO S3-compatible uploads via presigned URLs in `services/storage_service.py`; CORS via `MINIO_API_CORS_ALLOW_ORIGIN`. |

## Testing

| Layer | Framework | Notes |
|---|---|---|
| Backend unit | pytest + pytest-asyncio | 80%+ coverage required |
| Backend integration | pytest + AsyncClient | In-memory SQLite |
| Frontend unit | Vitest + Testing Library | Use existing patterns |
| Frontend E2E | Playwright | 13 spec files |

## Key Environment Variables

See `.env.example` for the full list.

| Variable | Example |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://admin:admin_password@localhost:5432/ai20k_db` |
| `REDIS_URL` | `redis://localhost:6379/0` |
| `S3_ENDPOINT_URL` | `http://localhost:9000` |
| `S3_ACCESS_KEY_ID` | `minioadmin` |
| `S3_SECRET_ACCESS_KEY` | `minioadmin123` |
| `S3_BUCKET_NAME` | `ai20k-documents` |
| `SECRET_KEY` | min 32 chars, change in production |
| `CORS_ORIGINS` | `["http://localhost:3000"]` |
| `ANTHROPIC_API_KEY` | `sk-ant-...` |

MinIO console: `http://localhost:9001` with local dev credentials from `.env.example`.

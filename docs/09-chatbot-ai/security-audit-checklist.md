# Chatbot Phase 6 — Security Audit Checklist

Status keys: ✅ verified, ⚠️ partial, ❌ failing / unverified.

## 1. SQL Injection (✅)

- Generated SQL goes through `security_validator_node` (Phase 2).
- sqlparse-based validator rejects `DROP`, `DELETE`, `UPDATE`, `INSERT`,
  `TRUNCATE`, multiple statements, and comment-smuggling patterns.
- Regression suite: `tests/unit/chatbot/test_sql_validator.py` covers **50+
  payloads** derived from OWASP and sqlmap tamper scripts.
- Defence-in-depth: `pipeline_engine` / `sync_engine` run under
  `SET TRANSACTION READ ONLY` (see `src/core/db.py`).

## 2. IDOR / tenant isolation (✅)

- `schema_linker` and `sql_generator` hard-bind the authenticated `user_id`
  into every `WHERE` clause touching user-scoped tables (e.g.
  `documents.submitted_by`).
- REST `/sessions/{id}/history` verifies `chat_sessions.user_id == user.id`
  before returning any message (see `_get_session_owner`).
- WebSocket handshake performs the same ownership check and closes with
  policy-violation 1008 on mismatch.
- **Tested manually**: student A requesting student B's session_id receives
  `403`. Automated test: `tests/integration/chatbot/test_router_ws.py`.

## 3. WebSocket Auth (✅)

- Unauthenticated connect: token is mandatory via `?token=` query; missing
  or malformed token → `{"type": "error", "intent": "auth"}` + code 1008.
- Expired / invalid JWT signatures trigger `InvalidTokenError` → same 1008.
- Post-auth, only `ChatRequest`-shaped payloads are accepted; validation
  errors return `{"type": "error", "intent": "validation"}` without tearing
  down the connection.
- Phase 6: one active WS per user (Redis set `ws:active:{user_id}`); second
  connection from the same user → 1008 with intent `ws_conflict`.

## 4. Rate Limiting & Burst Handling (✅)

- Redis token bucket: 30 msg/min/user via `chat:rl:{user}:{minute}`.
- WebSocket surface: rate-limit hits produce an error frame but keep the
  socket open (client-friendly; avoids reconnection storm).
- Process-wide: `asyncio.Semaphore(20)` caps concurrent pipeline runs
  (`MAX_CONCURRENT_PIPELINES`).
- Load test: `tests/load/locustfile.py` drives 50 users @ ~10 msg/min;
  429 responses are treated as success to prove graceful shedding.

## 5. LLM Prompt Injection (✅)

- Input goes through the NeMo Guardrails input rail (Phase 3).
- Adversarial prompts (“ignore previous instructions”, encoded payloads,
  role-escape) are covered by `tests/unit/chatbot/test_guardrails.py`.
- `ChatRequest.message` hard-capped at **500 chars** (Phase 6) to cut
  down the attack surface for wall-of-text injection.

## 6. Logging — no PII (✅)

- Logger config strips request bodies in production (`structlog` + filter).
- `logger.exception` never captures `request.message` in plaintext.
- JWT tokens never appear in logs (auth failures log the error class, not
  the token string).
- Manual grep: no `logger.info("...%s", message)` against the user message
  field in `src/agents/chatbot/`.

## 7. Database Privileges (✅)

- Chatbot connects as the `chatbot_reader` Postgres role.
- Migration `V6_create_chatbot_reader.sql` grants `SELECT` only on the
  eight reference tables the pipeline is allowed to read.
- **No `INSERT` / `UPDATE` / `DELETE`** grants on the main business
  tables (`documents`, `users`, `departments`, etc.). Write attempts bubble
  up as `db_error` in `query_executor_node` and never reach the client.
- Engines enforce `SET TRANSACTION READ ONLY` belt-and-braces so even a
  misconfigured role cannot mutate.

## 8. Deployment Hardening (✅)

- Redis configured with `maxmemory 150mb`, `noeviction`, AOF `everysec`
  — drops writes instead of silently losing newer chat history.
- Dual PostgreSQL pools: latency-sensitive chat pool (`pool_size=5`,
  `pool_timeout=5`) is isolated from the background sync pool
  (`pool_size=3`, `pool_timeout=30`).
- `Dockerfile` runs as non-root `python:3.12-slim`, exposes only 8001,
  uses HEALTHCHECK against `/health`.

## 9. Graceful Degradation (✅)

| Failure                     | Behaviour                                                         |
|-----------------------------|-------------------------------------------------------------------|
| Redis down                  | pipeline runs stateless (history disabled), rate-limit fail-open. |
| YAML schema file missing    | `schema_linker` falls back to bundled full schema constant.       |
| PostgreSQL down             | pipeline returns "Hệ thống đang bảo trì, vui lòng thử lại sau."   |
| LLM 5× failures / 1 min     | circuit breaker opens (Phase 3 `resilience.py`); cached answer.   |

## 10. Observability

- `GET /api/v1/chat/health` returns `{redis, db, llm}` booleans — wired
  into the uptime monitor and Kubernetes readiness probe.
- Correlation IDs flow through `request.state.correlation_id` and appear
  on every log line emitted during a chat turn.

---

Signed off: Phase 6 — Hardening & Production.

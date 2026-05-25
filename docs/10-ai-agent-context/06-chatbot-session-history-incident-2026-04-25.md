# INCIDENT CONTEXT: Chatbot Session/History Failures (2026-04-25)

## 1) Scope

This document captures a full incident chain around chatbot session creation and history retrieval on AI Worker (`:8001`), including root causes, fixes, and verification steps.

Audience:
- Future AI agents working on this repo
- Developers debugging local/prod-like chatbot failures

Related endpoints:
- `POST /api/v1/chat/sessions`
- `GET /api/v1/chat/sessions/{session_id}/history`
- `WS /api/v1/chat/ws/{session_id}`

---

## 2) Initial Symptoms

### Symptom A — Service unreachable
- Frontend request to `http://localhost:8001/api/v1/chat/sessions` failed because AI Worker was not running.

### Symptom B — History returns 404
- Request:
  - `GET /api/v1/chat/sessions/2afc8f7f-f6ba-42ee-bd5c-ad164b571039/history`
- Response:
  - `404 Not Found`
  - `{"detail":"Session not found"}`

### Symptom C — Session create looked successful but was fake
- `POST /api/v1/chat/sessions` returned `201` with a `session_id`
- But DB did not contain that session, then `/history` failed with 404.

---

## 3) Root Cause Breakdown

This was not one bug; it was a layered failure chain.

### Root Cause 1 — Missing schema column (`title`)
- AI Worker logs showed:
  - `UndefinedColumnError: column "title" of relation "chat_sessions" does not exist`
- Chatbot router inserts into `chat_sessions(id, user_id, locale, title, created_at)`.
- DB schema did not yet have `title`.

Impact:
- Session write failed.
- Old code path still returned ephemeral-looking success response, causing misleading UX and downstream 404.

### Root Cause 2 — Datetime type mismatch (aware vs naive)
- Error:
  - `can't subtract offset-naive and offset-aware datetimes`
- `chat_sessions.created_at` is `TIMESTAMP WITHOUT TIME ZONE`.
- Code passed timezone-aware UTC datetime in SQL bind.

Impact:
- Session insert failed even after some schema changes.

### Root Cause 3 — Read-only transaction for write path
- Error:
  - `ReadOnlySQLTransactionError: cannot execute INSERT in a read-only transaction`
- AI Worker DB layer defaults many dependencies to read-only sessions by design.
- Session create path needs write-capable session.

Impact:
- `POST /sessions` could still fail with 500 if write path bound to read-only transaction.

---

## 4) Fixes Implemented

## 4.1 Schema migration
- Added migration:
  - `apps/backend/alembic/versions/0008_add_title_to_chat_sessions.py`
- Purpose:
  - Add `title` column to `chat_sessions`.

Applied with:
- `alembic upgrade head`
- Confirmed `alembic_version = 0008`

## 4.2 Chatbot session insert hardening
- File:
  - `apps/ai-worker/src/agents/chatbot/router.py`
- Changes:
  1. Normalize DB insert timestamp to naive datetime for `created_at`:
     - `now.replace(tzinfo=None)`
  2. Ensure `create_session` uses write-capable session factory (`get_write_session_factory`) instead of default read-only dependency.
  3. Keep robust fallback when DB write fails:
     - store ephemeral session marker in Redis with TTL
     - do not lose user flow

## 4.3 History endpoint fallback for ephemeral sessions
- File:
  - `apps/ai-worker/src/agents/chatbot/router.py`
- Change:
  - If DB has no session row, check Redis ephemeral marker.
  - If marker belongs to current user: return `[]` (empty history) instead of `404`.

Why this matters:
- Prevents false “Session not found” right after creating a session in degraded write scenarios.

---

## 5) Verification Performed

1. AI Worker health:
   - `GET http://localhost:8001/health` => `{"status":"ok","service":"ai-worker"}`
2. Session create:
   - `POST /api/v1/chat/sessions` with valid bearer token => success response with `session_id`
3. History read for same session:
   - `GET /api/v1/chat/sessions/{session_id}/history` => returns empty list (`[]`) instead of 404 in no-message case
4. Lint check:
   - no lint errors on edited files

---

## 6) Operational Guidance for Future Agents

When chatbot `/sessions` or `/history` fails, debug in this order:

1. **Service up/down**
   - Check `:8001/health`
2. **Schema consistency**
   - Check `alembic_version`
   - Verify `chat_sessions` has required columns (`agent_type`, `title`)
3. **Transaction mode**
   - Confirm write paths use write-capable session factory
4. **Datetime type compatibility**
   - Match DB `timestamp without time zone` with naive datetime values
5. **Fallback behavior**
   - Ensure degraded mode returns consistent UX (`[]` for known ephemeral sessions), not misleading 404

---

## 7) Known Tradeoff

Ephemeral session fallback improves resilience but means:
- Session may exist in Redis marker without full DB persistence during degraded write windows.
- History returns `[]` for owner instead of 404, prioritizing continuity over strict persistence semantics.

This is intentional for local/dev robustness and degraded runtime behavior.

---

## 8) Files Touched During Incident Fix

- `apps/backend/alembic/versions/0008_add_title_to_chat_sessions.py` (new)
- `apps/ai-worker/src/agents/chatbot/router.py` (updated)

---

## 9) Follow-up Incident: WebSocket Active-Session Conflict Loop

### Symptom
- Chat UI showed: `another active session detected`
- User reported repeated reconnect/reset behavior (request spam in Network tab).
- After initial mitigation, reconnect loop stopped but conflict error still appeared.

### Root Cause
- Server-side WS session registry enforced single active connection and rejected new connection if an old/stale one still existed.
- In local/dev flows (refresh, tab switch, stale socket), stale active markers can remain briefly and block legitimate new connections.

### Fix Implemented (Server)
- File:
  - `apps/ai-worker/src/agents/chatbot/router.py`
- Change in Redis WS-claim logic:
  - from strict reject-if-active
  - to **latest connection wins** (new connection atomically replaces old marker)
- Rationale:
  - reduces false conflict after refresh/crash/tab handoff
  - keeps UX stable while still preserving single active session semantics

### Fix Implemented (Frontend Debug + Stability)
- Files:
  - `apps/frontend/src/services/chatService.ts`
  - `apps/frontend/src/components/chatbot/useChatWebSocket.ts`
- Added detailed console diagnostics:
  - HTTP create/history errors now log URL, status, request id (if present), and raw response body
  - WebSocket error payloads logged explicitly (`server error message`)
  - WebSocket close events logged with `code`, `reason`, `wasClean`, and reconnect decision
- Hook stabilization:
  - use stable `sessionIdRef` to avoid stale closure behavior around reconnect/connect cycles

### Verification Outcome
- User confirmed: chatbot can send/receive messages again (`chat được với AI chatbot`).
- Reconnect loop no longer occurs.
- Remaining diagnostics are now visible in browser console when failures happen.

---

## 10) Recommended Policy for Future Agents

For chatbot WS ownership conflicts in this repo:

1. Prefer **latest-connection-wins** over hard reject for local/dev resilience.
2. Avoid silent catches in client chat bootstrap; always emit structured debug logs.
3. Treat close code `1008` as policy/auth signal; do not blind-retry forever.
4. Keep session bootstrap idempotent and stable across rerenders (use refs for active session state when needed).


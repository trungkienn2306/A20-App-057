# Chatbot Incident Checklist (Quick Triage)

Use this checklist when chatbot fails on role-based routes:
- Student:
  - `POST /api/v1/student-chat/sessions`
  - `GET /api/v1/student-chat/sessions/{id}/history`
  - `WS /api/v1/student-chat/ws/{id}`
- Non-student (`admin`/`staff`/`approver`):
  - `POST /api/v1/admin-chat/sessions`
  - `GET /api/v1/admin-chat/sessions/{id}/history`
  - `WS /api/v1/admin-chat/ws/{id}`

Related full context:
- `docs/10-ai-agent-context/06-chatbot-session-history-incident-2026-04-25.md`

---

## 0) Confirm Scope First

- Confirm role first:
  - `student` must call `/student-chat/*`
  - `admin`/`staff`/`approver` must call `/admin-chat/*`
- If request still hits `/api/v1/chat/*`, treat as stale frontend config/route issue.
- Is the error from **HTTP** (`sessions`, `history`) or **WebSocket** (`ws`)?
- Copy exact error payload/status from Network tab.
- Keep one browser tab only while triaging (reduce session-conflict noise).
- If payload says `Invalid token: Signature has expired`, treat as token-expired
  incident (clear session token + login again), not backend schema issue.

---

## 1) Service Availability

- Check backend:
  - `GET http://localhost:8000/health` (or project health endpoint)
- Check ai-worker:
  - `GET http://localhost:8001/health`

If `ERR_CONNECTION_REFUSED` on `:8001`:
- Start/restart ai-worker before doing anything else.
- Ensure ai-worker dependencies are installed in its own `.venv`:
  - `pip install -r apps/ai-worker/requirements.txt`

---

## 2) Database + Migration State

- Verify DB reachable from app.
- Verify Alembic revision:
  - expected >= `0008`
- Verify `chat_sessions` has required columns:
  - `agent_type`
  - `title`

If missing:
- run migration `alembic upgrade head`
- restart relevant services.

---

## 3) Session Creation Path

If `POST /sessions` is `500`:
- inspect ai-worker logs for:
  - `UndefinedColumnError` => missing migration/schema drift
  - `ReadOnlySQLTransactionError` => write path bound to read-only session
  - datetime bind error (`offset-naive/aware`) => timestamp mismatch
  - `ModuleNotFoundError: No module named 'psycopg2'` => missing runtime driver for
    SQLDatabase pipeline path (install `psycopg2-binary`)
  - `Admin chatbot pipeline is temporarily unavailable` on non-student role =>
    inspect ai-worker agent logs for role-specific pipeline crash

Fix then retest:
1. create session
2. fetch history same session id

---

## 4) History Path

If `GET /history` is `404 Session not found` right after create:
- check whether session row is actually persisted in `chat_sessions`.
- if create returned success but DB write failed, verify ephemeral fallback behavior:
  - owner should receive `[]` (empty history), not false 404.

---

## 5) WebSocket Conflict / Loop

If UI shows `another active session detected`:
- confirm reconnect is not looping forever.
- verify policy behavior:
  - latest connection should replace stale marker (latest-connection-wins).

If close code is `1008`:
- treat as policy/auth signal; avoid blind infinite reconnect.

---

## 6) Frontend Debug Signals (Expected)

In browser console, check for:
- `[chatService] HTTP error` with status + response body
- `[useChatWebSocket] server error message`
- `[useChatWebSocket] websocket closed` with code/reason
- `[useChatWebSocket] connect failed`

If these logs are missing:
- ensure latest frontend code is loaded (hard refresh, clear cache if needed).

For **Admin chatbot** specifically:
- UI should surface HTTP context for 401/403/429/503 instead of generic fallback.
- 401 should trigger re-auth flow (token expired / unauthorized).
- WebSocket server error frames should use `detail`; frontend should display that field.

---

## 7) Minimum Verification Before Closing Incident

Must pass all:
1. Student role: create/send via `/student-chat/*` succeeds
2. Admin role: create/send via `/admin-chat/*` succeeds
3. Staff role: create/send via `/admin-chat/*` succeeds
4. Approver role: create/send via `/admin-chat/*` succeeds
5. `GET /history` for returned session id does not false-404
6. WebSocket connects and receives at least one response chunk
7. No reconnect loop in Network tab

---

## 8) Incident Notes Template (Copy/Paste)

- **Symptom:**  
- **Endpoint(s):**  
- **Status code(s):**  
- **Root cause:**  
- **Fix applied:**  
- **Files changed:**  
- **Verification evidence:**  
- **Residual risk / follow-up:**  

---

## 9) Latest Incident Update (2026-04-30)

- **Incident:** Non-student chatbot unstable across roles (`404` old route, `503` pipeline).
- **Root causes fixed:**
  - Legacy frontend default route still pointed to `/api/v1/chat/*`.
  - ai-worker runtime missing `psycopg2` for admin pipeline DB path.
  - `approver` role reached admin pipeline with unsupported role handling.
  - Admin WS error frame parsing in frontend did not read `detail`.
- **Fix status:** Closed after multi-role smoke verification:
  - `student`: PASS
  - `admin`: PASS
  - `staff`: PASS
  - `approver`: PASS

### Follow-up hardening (PR #28 review)

- **Incident:** Timeout wrapper around admin pipeline could leave invoke lifecycle ambiguous under load.
- **Root causes fixed:**
  - REST/WS path previously relied on implicit cancellation side effects.
  - Memory write lock strategy used wait-based row lock (`FOR UPDATE`) under burst writes.
- **Fix applied:**
  - Split pipeline execution into two explicit phases:
    - semaphore acquire timeout => busy response
    - invoke timeout => explicit `cancel()` + awaited cancellation cleanup
  - Keep existing user-facing error wording (`busy` vs `temporarily unavailable`).
  - Switch parent-row lock to `FOR UPDATE NOWAIT` in student/admin memory writers, keep retry/backoff.
- **Verification evidence:**
  - `apps/ai-worker/tests/admin_agent/test_router.py` (busy + invoke-timeout regression paths)
  - `apps/ai-worker/tests/unit/student_agent/test_memory_conversation.py`
  - `apps/ai-worker/tests/unit/admin_agent/test_memory_conversation.py`
  - Targeted suite result: `33 passed`.


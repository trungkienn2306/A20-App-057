# BUG REPORT & GUIDELINE: Auth + Chatbot Config Incidents

## 1. Context
This document records production-impacting incidents around authentication and chatbot session creation caused by config/schema drift. It is intended for future agents and maintainers to debug faster and avoid repeating the same failures.

## 2. Incident A: JWT Signature Verification Mismatch (`401`)

### Symptom
- Frontend received `401 Unauthorized` with detail:
  - `{"detail": "Invalid token: Signature verification failed."}`
- Failing endpoint:
  - `/api/v1/student-chat/sessions`

### Root Cause
This issue was caused by three combined factors:

1. **Env mismatch between root and backend**
   - `/.env` and `apps/backend/.env` had different `JWT_SECRET_KEY` values.
   - Backend signed token with key A, AI worker verified with key B.

2. **Stale browser token**
   - Browser local storage still contained a token signed by the old key.
   - Even after env sync + restart, old token kept failing verification.

3. **Cached backend settings**
   - Backend uses `@lru_cache(maxsize=1)` for settings.
   - `.env` edits do not apply until hard restart.

### Resolution
1. Standardized DB port to `5432`.
2. Treated `/.env` as source of truth.
3. Synced `apps/backend/.env` with team standard.
4. Ensured `JWT_SECRET_KEY` is identical in both env files.
5. Hard-restarted backend + AI worker.
6. Cleared browser state and logged in again.

## 3. Incident B: Login `500` (`POST /api/v1/auth/login`)

### Symptom (Observed)
- Request: `POST http://localhost:8000/api/v1/auth/login`
- Body:
  - `email: sv001@student.university.edu.vn`
  - `password: Student@123456`
- Result: `500 Internal Server Error`

### Real Root Cause
This looked like JWT/config regression but was actually DB auth failure:

`asyncpg.exceptions.InvalidPasswordError: password authentication failed for user "admin"`

Important detail:
- Docker PostgreSQL applies `POSTGRES_PASSWORD` only on first init of volume.
- After many config changes, `.env` looked correct but actual role password in persisted volume had drifted.
- Backend failed before auth logic completed, so login returned 500.

### How We Fixed It
1. Verified container health and user row.
2. Reset DB role password inside container:

```sql
ALTER USER admin WITH PASSWORD 'admin_password';
```

3. Restarted backend.
4. Re-tested login and confirmed token response.

## 4. Incident C: Chatbot Session API Error (`POST /api/v1/chat/sessions`)

### Symptom (Observed)
- Request: `POST http://localhost:8001/api/v1/chat/sessions`
- Body:
  - `{"locale":"vi"}`
- Result: request failed (service unavailable and/or session create failed).

### Real Root Cause
Two independent issues:

1. **AI worker not running on port `8001`**
   - Frontend request could not connect.

2. **Missing DB schema migration**
   - AI worker logs showed:
   - `UndefinedColumnError: column "agent_type" of relation "chat_sessions" does not exist`
   - Migration `0007` (`add agent_type to chat_sessions`) was not applied.
   - This also caused downstream FK errors when writing `chat_messages`.

### How We Fixed It
1. Ran backend migration:
   - `alembic upgrade head`
2. Verified:
   - `alembic_version = 0007`
   - `chat_sessions.agent_type` exists
3. Started AI worker on `:8001`.
4. Re-tested end-to-end:
   - `POST /api/v1/chat/sessions` succeeded and returned `session_id`.

## 5. Fast Diagnostic Checklist

When auth/chat requests fail, classify in this order:

1. **Service availability**
   - Is backend `:8000` up?
   - Is ai-worker `:8001` up?

2. **Database health and credentials**
   - Can app connect using current `DATABASE_URL`?
   - Any `asyncpg` auth/connection errors?

3. **Schema version**
   - Check `alembic_version`
   - Confirm required columns exist (for this case: `chat_sessions.agent_type`)

4. **Config sync**
   - `JWT_SECRET_KEY` and `DATABASE_URL` consistent across env files
   - Restart services after env edits (`@lru_cache` in settings)

5. **Client state**
   - Clear browser token/local storage to eliminate stale JWT

## 6. Strict Rules for Future Agents

> **RULE 1: KEEP JWT IN SYNC**
> If `JWT_SECRET_KEY` changes, update both:
> - `/.env`
> - `apps/backend/.env`

> **RULE 2: RESTART AFTER ENV CHANGES**
> Do not rely on hot-reload for `.env` updates.
> Hard-restart backend and ai-worker.

> **RULE 3: CHECK DB BEFORE BLAMING JWT**
> For login/session `500`, inspect backend/worker logs for `asyncpg` and schema errors first.

> **RULE 4: ENSURE MIGRATIONS ARE CURRENT**
> Before debugging app logic, verify `alembic upgrade head` has been run for local DB.

> **RULE 5: ASK USER TO CLEAR BROWSER STATE**
> After JWT/config changes, request logout/clear site data and re-login.

# Timezone-Aware Datetime Migration Plan

## Goal

Migrate the backend from UTC-naive datetime handling to timezone-aware UTC datetimes end-to-end, so every API response emits ISO 8601 timestamps with an explicit timezone offset, for example `2026-05-16T10:00:00+00:00`.

This fixes the current production symptom where newly submitted documents and notifications appear as `7 giờ trước` in Vietnam because the API returns UTC timestamps without `Z` or `+00:00`, and browsers parse them as local UTC+7 time.

## Current Problem

The backend currently creates UTC timestamps and then strips timezone information:

```python
datetime.now(timezone.utc).replace(tzinfo=None)
```

This produces values that serialize as:

```text
2026-05-16T10:00:00
```

That string is ambiguous. JavaScript parses it as local time, not UTC, so a UTC timestamp is shifted by the user's local timezone.

## Target State

| Layer | Target behavior |
|---|---|
| Python application | Use timezone-aware UTC datetimes: `datetime.now(timezone.utc)` |
| Database | Store timestamps in timezone-aware columns where supported, preferably PostgreSQL `TIMESTAMP WITH TIME ZONE` / `timestamptz` |
| API schemas | Serialize all datetime fields with explicit UTC offset |
| Frontend | Continue using `new Date(...)`; no manual timezone patching required |
| Tests | Assert API datetime strings include timezone information |

## Scope

### Backend models

Update datetime columns in these models:

- `apps/backend/app/models/document.py`
- `apps/backend/app/models/notification.py`
- `apps/backend/app/models/approval.py`
- `apps/backend/app/models/user.py`
- `apps/backend/app/models/department.py`
- `apps/backend/app/models/document_type.py`

### Backend services and endpoints

Replace all timestamp creation patterns like:

```python
datetime.now(timezone.utc).replace(tzinfo=None)
```

with:

```python
datetime.now(timezone.utc)
```

Known files to update:

- `apps/backend/app/api/v1/documents.py`
- `apps/backend/app/services/notification_service.py`
- `apps/backend/app/services/claim_service.py`
- Any other backend file found by searching for `replace(tzinfo=None)` or `utcnow()`

### Database migrations

Add an Alembic migration that converts timestamp columns to timezone-aware storage.

For PostgreSQL, convert relevant columns to `TIMESTAMP(timezone=True)` / `timestamptz` while preserving existing UTC-naive values as UTC.

Example SQL shape:

```sql
ALTER TABLE documents
  ALTER COLUMN created_at TYPE TIMESTAMP WITH TIME ZONE
  USING created_at AT TIME ZONE 'UTC';
```

Apply the same pattern to every affected datetime column.

## Migration Strategy

### Phase 1 — Inventory and tests first

1. Search backend for all datetime creation and serialization paths:
   - `replace(tzinfo=None)`
   - `datetime.utcnow()`
   - `datetime.now()` without `timezone.utc`
   - manual `.isoformat()` in API responses
2. Add failing tests that document the expected API contract:
   - document list/detail timestamps include `+00:00` or `Z`
   - notification timestamps include `+00:00` or `Z`
   - claim timestamps include timezone when returned
   - review history timestamps include timezone
3. Add model/unit tests for aware datetime defaults.

Verification:

```bash
cd apps/backend
.venv/Scripts/python -m pytest tests/unit tests/integration -k "datetime or notification or document"
```

Expected result before implementation: new tests fail because timestamps are timezone-naive.

### Phase 2 — Application code change

1. Replace UTC-naive timestamp creation with timezone-aware UTC.
2. Update SQLModel fields to use timezone-aware SQLAlchemy columns where needed.
3. Keep comparisons safe by normalizing any legacy naive values read from DB as UTC during the transition.
4. Remove transition normalization only after database migration and data verification are complete.

Implementation preference:

```python
from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
```

Use one shared helper if the repeated timestamp creation remains widespread.

Verification:

```bash
cd apps/backend
.venv/Scripts/python -m pytest
```

### Phase 3 — Alembic migration

1. Create a migration that alters all affected timestamp columns to timezone-aware columns.
2. Use `AT TIME ZONE 'UTC'` so existing naive values are interpreted as UTC, not server-local time.
3. Include downgrade logic that converts aware timestamps back to UTC-naive only if rollback is required.
4. Test migration on a database copy before production.

Candidate columns:

| Table | Columns |
|---|---|
| `documents` | `created_at`, `updated_at`, `sla_deadline`, `locked_at` |
| `notifications` | `created_at` |
| `approvals` | `created_at` |
| `users` | `created_at`, `updated_at`, `last_login_at` |
| `departments` | `created_at` |
| `document_types` | `created_at`, `updated_at` |

Verification:

```bash
cd apps/backend
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m pytest
```

Manual DB verification:

```sql
SELECT created_at, pg_typeof(created_at) FROM documents ORDER BY created_at DESC LIMIT 5;
SELECT created_at, pg_typeof(created_at) FROM notifications ORDER BY created_at DESC LIMIT 5;
```

### Phase 4 — API contract verification

Validate live API responses include explicit timezone offsets.

Endpoints to check:

- `GET /api/v1/documents/grouped`
- `GET /api/v1/documents/review-history`
- `GET /api/v1/documents/my`
- `GET /api/v1/documents/{document_id}`
- `GET /api/v1/notifications`
- `POST /api/v1/documents/e-form`
- `POST /api/v1/documents/upload`

Expected response shape:

```json
{
  "created_at": "2026-05-16T10:00:00+00:00",
  "updated_at": "2026-05-16T10:00:00+00:00"
}
```

### Phase 5 — Frontend regression check

No frontend workaround should be required. Verify the existing UI displays correct relative times after the API fix.

Critical checks:

1. Submit a new e-form as student.
2. Log in as staff/admin.
3. Open notification bell.
4. Confirm the new submission shows `Vừa xong` or a small minute count, not `7 giờ trước`.
5. Confirm staff queue SLA shows the expected remaining time.
6. Confirm document detail and review history dates still render correctly.

## Rollout Plan

1. Deploy backend migration and code together during a low-traffic window.
2. Run Alembic migration before starting the new backend containers.
3. Smoke test submission and notification flows immediately after deploy.
4. Watch backend logs for datetime comparison errors, especially naive-vs-aware comparison exceptions.
5. If errors appear, roll back application code and database migration together using the migration downgrade.

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Naive-vs-aware comparison error | Runtime 500s in document/SLA logic | Update all comparisons and add tests around SLA calculation |
| Existing DB data interpreted as local time | Historical timestamps shift | Use `AT TIME ZONE 'UTC'` in migration |
| SQLite tests differ from PostgreSQL behavior | False confidence in tests | Keep unit tests for serialization and run one PostgreSQL migration smoke test before production |
| Manual `.isoformat()` bypasses Pydantic serialization | Some endpoints still return naive strings | Search and update all `.isoformat()` API response construction |
| Frontend caches old responses | UI still briefly shows old relative time | Invalidate React Query caches by reload; no code workaround needed |

## Acceptance Criteria

- All backend timestamp creation uses timezone-aware UTC.
- No production code uses `datetime.utcnow()` or `replace(tzinfo=None)` for persisted timestamps.
- PostgreSQL timestamp columns are timezone-aware where applicable.
- API datetime strings include `+00:00` or `Z`.
- Newly submitted documents and notifications no longer show `7 giờ trước` immediately after submission.
- Backend tests pass.
- Staff dashboard and notification bell are manually verified after deployment.

## Recommended Implementation Order

1. Add tests for API timezone contract.
2. Introduce shared `utc_now()` helper.
3. Replace timestamp creation call sites.
4. Update model column definitions to timezone-aware columns.
5. Add Alembic migration using `AT TIME ZONE 'UTC'`.
6. Update manual `.isoformat()` response paths.
7. Run backend tests.
8. Run local or staging smoke test through student submission and staff queue.

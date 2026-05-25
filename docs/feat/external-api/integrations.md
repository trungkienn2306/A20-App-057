# Integration Layer Codemap

**Path**: `apps/backend/app/integrations/`
**Status**: Active — mock adapters wired, real adapter stubs ready
**Last updated**: 2026-04-21

---

## Overview

The Integration Layer provides a **future-ready Adapter Pattern** for calling
external university systems (SIS, HRM, SMS). All adapters run in **mock mode**
by default — no real API credentials required during development. Switch to
real adapters by changing a single environment variable.

---

## Directory Structure

```
app/integrations/
├── __init__.py          Package docstring
├── base.py              Protocol interfaces + shared dataclasses
├── cache.py             Redis TTL cache wrapper
├── depends.py           FastAPI Depends() — per-request service factory
├── factory.py           AdapterFactory — mock vs real selection
├── service.py           ExternalIntegrationService — orchestrator
├── sis/
│   ├── __init__.py
│   ├── mock_adapter.py  Reads mock_data/students.json
│   └── real_adapter.py  Stub — raises NotImplementedError
├── hrm/
│   ├── __init__.py
│   ├── mock_adapter.py  Reads mock_data/staff.json
│   └── real_adapter.py  Stub — raises NotImplementedError
├── sms/
│   ├── __init__.py
│   ├── mock_adapter.py  Logs message, returns delivered=True
│   └── real_adapter.py  Stub — raises NotImplementedError
└── mock_data/
    ├── students.json    Seed-aligned: SV2021001, SV2021002 match seed_data.py
    └── staff.json       NV001, NV002, NV003 mock staff records
```

---

## Key Types (base.py)

| Type | Description |
|------|-------------|
| `AdapterMode` | `"mock"` or `"real"` |
| `EnrollmentStatus` | `ACTIVE`, `SUSPENDED`, `GRADUATED`, `DEFERRED` |
| `IntegrationResult[T]` | Generic result wrapper with `.ok()` / `.fail()` factories |
| `StudentSISProfile` | Student academic dataclass (SIS response) |
| `StaffHRMProfile` | Staff HR dataclass (HRM response) |
| `SMSNotificationResult` | SMS dispatch confirmation |
| `SISAdapterProtocol` | Structural protocol — all SIS adapters must satisfy |
| `HRMAdapterProtocol` | Structural protocol — all HRM adapters must satisfy |
| `SMSAdapterProtocol` | Structural protocol — all SMS adapters must satisfy |

---

## Data Flow

```
Document submit (student)
    └─→ documents.py POST /upload or POST /e-form
        └─→ _get_student_sis_id(user_uuid, session) → "SV2021001"
        └─→ ExternalIntegrationService.enrich_student_context("SV2021001")
            └─→ IntegrationCache.get("sis", "student", "SV2021001")
                ├─ Cache HIT  → return cached StudentSISProfile
                └─ Cache MISS → SISAdapter.get_student_profile("SV2021001")
                    ├─ mock: read mock_data/students.json
                    └─ real: call SIS REST API
            └─→ IntegrationResult.to_context_dict()
                ├─ success → {student_id, gpa, tuition_debt, ...}
                └─ failure → {sis_error: "reason"}
        └─→ doc.external_context = context dict  (stored in JSONB)
        └─→ session.commit()

Staff review GET /api/v1/documents/{id}
    └─→ document_service.get_document_detail()
        └─→ returns doc.external_context in DocumentDetail

Frontend staff review page
    └─→ if external_context.student_id is string:
        └─→ <StudentSISPanel studentId={...} />
            └─→ React Query: GET /integrations/mock/student-sis/{id}
                └─→ integrations.py → ExternalIntegrationService → SISAdapter
```

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/integrations/mock/student-sis/{student_id}` | Fetch student SIS profile |
| GET | `/api/v1/integrations/mock/staff-hrm/{staff_id}` | Fetch staff HRM profile |

Both endpoints accept string IDs (e.g. `SV2021001`, `NV001`) and return
a JSON payload with an extra `source` and `cached` field for observability.

---

## Mock Data Alignment

`mock_data/students.json` is aligned with `scripts/seed_data.py`:

| student_id | full_name | email |
|------------|-----------|-------|
| SV2021001 | Hoàng Văn Em | sv001@student.university.edu.vn |
| SV2021002 | Nguyễn Thị Phương | sv002@student.university.edu.vn |

Any unknown `student_id` returns a graceful default profile (enrollment_status=ACTIVE).

---

## Caching

Redis key format: `integration:{adapter}:v1:{entity_type}:{entity_id}`

| Adapter | TTL | Rationale |
|---------|-----|-----------|
| SIS | 600 s (10 min) | Student status rarely changes mid-day |
| HRM | 1800 s (30 min) | Staff schedule is checked less frequently |
| SMS | No cache | Fire-and-forget; do not cache delivery status |

Cache errors are silently logged — Redis outage never blocks document submission.

---

## Environment Variables

```bash
# Adapter mode: mock (default) | real
SIS_ADAPTER=mock
SIS_BASE_URL=https://sis.university.edu.vn/api/v1
SIS_API_KEY=

HRM_ADAPTER=mock
HRM_BASE_URL=https://hrm.university.edu.vn/api/v1
HRM_API_KEY=

SMS_ADAPTER=mock
SMS_API_KEY=
SMS_SENDER_ID=UNIVERSITY
```

---

## Related Files

| File | Role |
|------|------|
| `apps/backend/app/api/v1/documents.py` | SIS enrichment on document submit |
| `apps/backend/app/api/v1/integrations.py` | Gateway API endpoints |
| `apps/backend/app/schemas/integrations.py` | API response schemas |
| `apps/frontend/src/services/integrations.ts` | Frontend API calls |
| `apps/frontend/src/types/integrations.ts` | Frontend TypeScript types |
| `apps/frontend/src/app/staff/documents/[id]/StudentSISPanel.tsx` | SIS display panel |
| `apps/backend/tests/unit/test_integration_layer.py` | Unit tests (18 tests) |
| `docs/external-api-swap-guide.md` | How to swap mock → real adapters |
| `docs/external-api-integration-design.md` | Architecture design document |

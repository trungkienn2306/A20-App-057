# Backend Implementation Plan — Ground Truth Compliance

## Requirements Restatement

Review and fix existing backend code against `01-backend-logic-context.md` and `01-database-schema.md`.
Then implement all missing backend features (Section 9.3 of the Ground Truth) to make the system fully functional.

**Git rules**: commit + push on `feat/core-workflow` after each completed phase. Messages: concise, max 15 words, professional format.

---

## Current State Audit — GAP Analysis

### 🔴 CRITICAL Gaps (P1)

| # | Gap | Current State | Required State |
|---|---|---|---|
| 1 | **`submission_type` column missing on `Document`** | Not in model | `SCAN \| EFORM \| FULL` enum column, NOT NULL |
| 2 | **`DocumentType` missing 4 columns** | Only `name`, `sla_hours`, `workflow_steps`, `required_fields` | Missing: `description`, `is_active`, `allow_scan`, `allow_eform`, `form_schema`, `updated_at` |
| 3 | **`Approval` missing 4 audit columns** | Only `document_id`, `actor_id`, `action`, `comment`, `created_at` | Missing: `step_index`, `dept_id`, `previous_status`, `new_status` |
| 4 | **FSM REJECT is hard-coded TERMINAL** | `fsm_service.py` line 89: always `doc.status = DocumentStatus.REJECTED` | MUST read `on_reject` config from `workflow_steps[step]` |
| 5 | **FSM doesn't check role-step matching** | No check that `actor.role == step.role` | Ground Truth §4.1 Rule 2: MANDATORY |
| 6 | **FSM Approval audit row incomplete** | `Approval(document_id, actor_id, action, comment)` only | Must include `step_index`, `dept_id`, `previous_status`, `new_status` |
| 7 | **E-Form sets wrong initial status** | `PENDING_REVIEW_MANUAL` (line 253 documents.py) | Should be `SUBMITTED` → auto-route to `ROUTED_STEP_0` |
| 8 | **E-Form stores data in wrong column** | `extracted_data=body.form_data` (line 286) | Should be `form_data` column (separate from AI data) |
| 9 | **`Document.file_url` is NOT NULL** | `file_url: str = Field(nullable=False)` | Must be nullable for EFORM submissions (no file) |
| 10 | **Document model missing `form_data` JSONB column** | Not in model | Required for EFORM/FULL submissions |
| 11 | **No form_data validation** | E-form endpoint doesn't validate against `form_schema` | Must validate server-side |
| 12 | **No `enforce_document_access()` centralized guard** | Inline IDOR check in `document_service.py` only for STUDENT | Ground Truth §8.3: centralized function for ALL roles |
| 13 | **User service missing dept_id validation** | `create_staff_user()` doesn't validate STAFF/APPROVER must have dept_id | Ground Truth §8.5 |
| 14 | **`DocumentTypeRead` schema missing fields** | Missing `description`, `is_active`, `allow_scan`, `allow_eform`, `form_schema` | Frontend already expects these |
| 15 | **`DocumentTypeUpdate` schema missing `form_schema`** | No `form_schema` field | Frontend PUT expects it |
| 16 | **`WorkflowStep` schema field names don't match GT** | Uses `step_order`, `role_required`, `ai_auto_route_capable` | GT uses `step_index`, `role`, `on_reject`, `dept_name`, `action_label` |

### 🟡 Missing Domain Exceptions

| Exception | Status |
|---|---|
| `ValidationException` (422) | Missing — needed for form_data validation |

### ✅ Already Correct

- CORS middleware ✅
- Correlation-ID middleware ✅
- Global error handler ✅
- JWT auth + UserContext ✅
- Claim/Unclaim service ✅
- SLA on-the-fly calculation ✅
- Grouped query for staff dashboard ✅
- Department CRUD ✅
- Document status enum (all states) ✅
- ApprovalAction enum ✅
- Storage service ✅
- Queue service ✅

---

## Implementation Phases

### Phase 1: Database Model + Enum Additions
**Files**: `models/enums.py`, `models/document.py`, `models/document_type.py`, `models/approval.py`

1. Add `SubmissionType` enum to `enums.py`: `SCAN | EFORM | FULL`
2. **Document model** changes:
   - Add `submission_type: SubmissionType` (NOT NULL, default SCAN)
   - Add `form_data: Optional[Dict]` (JSONB, nullable)
   - Change `file_url` to nullable (`Optional[str]`)
3. **DocumentType model** changes:
   - Add `description: Optional[str]`
   - Add `is_active: bool` (default True)
   - Add `allow_scan: bool` (default True)
   - Add `allow_eform: bool` (default True)
   - Add `form_schema: Optional[Dict]` (JSONB, nullable)
   - Add `updated_at: datetime`
4. **Approval model** changes:
   - Add `step_index: int` (NOT NULL)
   - Add `dept_id: Optional[uuid.UUID]` (FK → departments)
   - Add `previous_status: str` (NOT NULL)
   - Add `new_status: str` (NOT NULL)

### Phase 2: Alembic Migration
**Files**: `alembic/versions/0002_add_missing_columns.py`

- Generate migration for all Phase 1 model changes
- Handle existing data: set defaults for new NOT NULL columns
- Add composite index on `documents.submission_type`

### Phase 3: Schema Updates
**Files**: `schemas/document_type.py`, `schemas/document.py`, `schemas/user.py`

1. **DocumentTypeCreate** — add `description`, `is_active`, `allow_scan`, `allow_eform`, `form_schema`
2. **DocumentTypeUpdate** — add `form_schema`, `description`, `is_active`, `allow_scan`, `allow_eform`
3. **DocumentTypeRead** — add all new fields
4. **WorkflowStep** — rename fields: `step_order`→`step_index`, `role_required`→`role`, add `dept_name`, `action_label`, `on_reject`
5. **EFormSubmitRequest** — add optional `resubmit_doc_id`
6. **DocumentDetail** — add `form_data`, `file_name`, `doc_type_id` for resubmit link
7. **ApprovalHistoryItem** — add `step_index`, `dept_name`, `previous_status`, `new_status`

### Phase 4: Domain Exceptions + Auth Guard
**Files**: `exceptions/domain.py`, `services/auth_guard.py`

1. Add `ValidationException` to `exceptions/domain.py`
2. Create `services/auth_guard.py` with:
   - `enforce_document_access(actor, doc)` — centralized IDOR check
   - `enforce_workflow_action(actor, doc, doc_type)` — FSM pre-check

### Phase 5: User Service — Dept Binding Validation
**Files**: `services/user_service.py`

1. `create_staff_user()` — add STAFF/APPROVER dept_id validation (raise if missing, validate FK)
2. `update_user()` — re-validate dept binding on role change, auto-null dept_id for STUDENT/ADMIN
3. Clear `locked_by_id` on docs when dept_id changes

### Phase 6: Form Validation Service
**Files**: `services/form_validator_service.py` (NEW)

Create server-side form_data validation against form_schema:
- Validate required fields
- Type checking per field type (SHORT_TEXT, NUMBER, DATE, EMAIL, etc.)
- max_length, min/max for SCALE
- Options validation for SINGLE_CHOICE, MULTI_CHOICE, DROPDOWN

### Phase 7: FSM Service Rewrite — on_reject Routing
**Files**: `services/fsm_service.py`

1. REJECT action: read `on_reject` from `workflow_steps[current_step_index]`
   - `TERMINAL_REJECT` → `status = REJECTED`
   - `RETURN_TO_STUDENT` → `status = NEEDS_UPDATE`
   - `ROUTE_TO_STEP` → rollback to target step
   - `ROUTE_TO_DEPT` → route to specific dept
2. Add role-step matching: `actor.role == step.role`
3. Populate full audit columns in Approval: `step_index`, `dept_id`, `previous_status`, `new_status`
4. Use `enforce_workflow_action()` guard

### Phase 8: Documents Endpoint Fixes
**Files**: `api/v1/documents.py`, `services/document_service.py`

1. **E-Form endpoint** (`POST /documents/e-form`):
   - Set `submission_type = EFORM`
   - Store data in `form_data` column (not `extracted_data`)
   - Set `file_url = None` (nullable now)
   - Set initial status `SUBMITTED` → auto-route to `ROUTED_STEP_0`
   - Validate `form_data` against `form_schema` via `form_validator_service`
   - Check `doc_type.is_active` and `doc_type.allow_eform`
2. **Upload endpoint** (`POST /documents/upload`):
   - Set `submission_type = SCAN` (or `FULL` if form_data present)
   - Check `doc_type.is_active` and `doc_type.allow_scan`
3. **Document detail** — use `enforce_document_access()`, add `form_data` to response
4. **Grouped endpoint** — use `enforce_document_access()` guard
5. **Workflow endpoint** — use `enforce_workflow_action()` guard

### Phase 9: DocumentType Service — Form Schema API
**Files**: `services/document_type_service.py`, `api/v1/admin/document_types.py`

1. `update_document_type()` — accept and save `form_schema`
2. Add `PUT /admin/document-types/{id}/form-schema` endpoint (dedicated)
3. Workflow step serialization — save `on_reject`, `dept_name`, `action_label`, `role`
4. Filter by `is_active` in public list endpoint

---

## Dependencies

```
Phase 1 (models) → Phase 2 (migration) → Phase 3 (schemas)
                                        → Phase 4 (guard)
                                        → Phase 5 (user svc)
                                        → Phase 6 (form validator)
Phase 3 + 4 + 6 → Phase 7 (FSM rewrite)
Phase 3 + 4 + 6 + 7 → Phase 8 (endpoint fixes)
Phase 3 → Phase 9 (doctype svc)
```

Phases 4, 5, 6 can run in parallel after Phase 3.
Phase 7 depends on 3 + 4.
Phase 8 depends on everything.

---

## Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Migration on existing data (new NOT NULL columns) | HIGH | Use defaults for all new columns; backfill existing rows |
| Breaking `file_url` NOT NULL → nullable | MEDIUM | E-form rows already have `file_url=""`, migration sets to NULL |
| `WorkflowStep` field rename (`step_order` → `step_index`) | HIGH | Must update ALL serialized JSONB data in `document_types` table |
| FSM rewrite affecting in-flight documents | MEDIUM | Old `on_reject` defaults to `TERMINAL_REJECT` (backward compat) |

---

## Complexity Estimate

| Phase | Complexity | Estimated effort |
|---|---|---|
| Phase 1: Models | LOW | 30 min |
| Phase 2: Migration | MEDIUM | 30 min |
| Phase 3: Schemas | MEDIUM | 45 min |
| Phase 4: Auth Guard | MEDIUM | 30 min |
| Phase 5: User Service | LOW | 20 min |
| Phase 6: Form Validator | MEDIUM | 45 min |
| Phase 7: FSM Rewrite | HIGH | 60 min |
| Phase 8: Endpoint Fixes | HIGH | 60 min |
| Phase 9: DocType Service | MEDIUM | 30 min |
| **Total** | | **~5.5 hours** |

# Báo cáo Triển khai — Developer 2

**Nhánh:** `feat/dev2-mvp-workflow`  
**Cập nhật lần cuối:** 2026-04-15  
**Người thực hiện:** Dev 2 (trungkienn2306@gmail.com)

---

## 1. Tổng quan nhiệm vụ Dev 2

Developer 2 phụ trách **Admin Portal, Staff Workflow, Document FSM Engine** và **tích hợp AI context** trong MVP:

| Nhóm | SRS | Mô tả |
|------|-----|-------|
| Master Data Admin | US-AD01 | CRUD Departments + DocumentTypes |
| Workflow Builder | US-AD03 | N-step workflow với dept assignments |
| Staff Swimlane | US-ST01 | Dashboard queue theo doc type |
| Document Review | US-ST02 | Split-screen review + approve/reject |
| Claim Lock | US-ST01 | Pessimistic lock chống race condition |
| FSM Engine | Core | Advance document qua các bước workflow |
| Review History | US-ST03 | Audit trail xử lý của staff |
| Admin Dashboard | US-AD00 | Stats tổng quan hệ thống |
| Frontend unification | UI/UX | Áp dụng design system Dev 1 cho tất cả màn Dev 2 |

---

## 2. Lịch sử Git Commits

### Phase 0 — Foundation (2026-04-13)

| Commit | Mô tả |
|--------|-------|
| `d1d3aef` | **Backend scaffold**: Pydantic config, Async SQLAlchemy, RFC 7807 error handler, CorrelationIdMiddleware, RBAC security (`get_current_user` + `require_role`), structured logging |
| `f66c0a1` | **Master data**: Department model + DocumentType model (UUID PK, workflow_steps JSONB), DepartmentService, DocumentTypeService, Admin CRUD routers, Workflow Builder endpoint |
| `c1193c1` | **Document + Approval models**: Document FSM model (UUID), Approval audit trail, ClaimService (SELECT FOR UPDATE), FSM engine (N-step approve/reject/revision/transfer), DocumentService (grouped list, SLA sort) |
| `0235983` | **Mock integrations**: SIS/HRM gateway endpoints cho AI context |
| `8601f2b` | **Frontend foundation**: Next.js skeleton với design system, API client (`apiClient` với auto-refresh token) |
| `ebe2f6a` | **Admin UI**: Departments CRUD page + DepartmentFormModal, Document-Types page + WorkflowBuilderModal, shared UI components (PageHeader, SurfaceCard, StatusBadge, FormField) |
| `a370782` | **Staff UI**: Swimlane dashboard (grouped by doc_type), Split-screen document review, RejectDialog, ApprovalHistoryPanel |
| `8209123` | **Backend tests**: pytest infrastructure, unit/integration tests cho tất cả services và endpoints |
| `f3a2bcb` | **Frontend tests**: Vitest unit tests + Playwright E2E specs |
| `1f16457` | **Hotfix**: SLA near-deadline logic, React render-phase setState bug, SurfaceCard style prop |

### Phase 1 — Merge Dev1 + Bugfixes (2026-04-13 → 2026-04-14)

| Commit | Mô tả |
|--------|-------|
| `87d69a0` | Apply init migration, wire local dev env |
| `8601f2b` | Frontend foundation |
| `b8ca9d6` | Fix student document upload + tracking flow (merge Dev1 fixes) |
| `824cfb1` | **Lớn**: Fix Dev2 UI/UX — Admin dashboard page mới, Staff swimlane rewrite, shared design-system components, API services fix |
| `89aea8a` | Student registration endpoint (từ Dev1 merge) |
| `73517e6` | Fix: remove implicit commit from GET session |
| `3feb024` | Fix: enforce JWT secret không phải default trong production |
| `6e9a3b1` | Fix: validate file size trước khi đọc vào memory (streaming) |

### Phase 2 — Merge Dev1 PR + Bug Fixes (2026-04-14 → 2026-04-15)

| Commit | Mô tả |
|--------|-------|
| `2eaa850` | Merge PR #7 (Dev1 MVP features) |
| `1041c52` | Merge PR #8 (Dev1 MVP additional) |
| `b8f7a2e` | Fix UTF-8 encoding trong log_hook.py (Windows cp1252 → UTF-8) |
| `57be27a` | Fix explicit database commit trong registration |
| `32f2e12` | Fix: improve file reading và validation logic |
| `c45a42e` | Fix: back-end URL + front-end API error (services URLs, PaginatedResponse unwrap) |
| `deac239` | Merge origin/dev → feat/dev2-mvp-workflow (conflict resolution: ưu tiên Dev1 frontend, combine backend) |

---

## 3. Chi tiết những gì đã implement

### 3.1 Backend — Models

#### `app/models/department.py`
```
- id: UUID (PK)
- name: str (unique)
- code: str (unique, ^[A-Z0-9_]+$)
- type: DepartmentType (OFFICE | FACULTY)
- created_at: datetime
```

#### `app/models/document_type.py`
```
- id: UUID (PK)
- name: str
- code: str (unique)
- sla_hours: int
- workflow_steps: List[WorkflowStep] (JSONB)
  - step_order: int (sequential từ 0)
  - dept_id: UUID
  - role_required: UserRole (STAFF | APPROVER)
  - ai_auto_route_capable: bool
- required_fields: dict (JSONB) — cho E-Form
```

#### `app/models/document.py` (Dev 2 version)
```
- id: UUID (PK)
- student_id: UUID (FK → users.id)
- doc_type_id: UUID (FK → document_types.id)
- status: DocumentStatus (enum)
- current_step_index: int (default 0)
- current_dept_id: UUID | None
- sla_deadline: datetime
- is_overdue: bool (computed)
- locked_by_id: UUID | None
- locked_at: datetime | None
- file_url: str
- file_name: str
- file_size: int
- content_type: str
- ocr_raw_text: str | None
- extracted_data: dict | None
- external_context: dict | None
- ai_confidence: float | None
```

#### `app/models/approval.py`
```
- id: UUID (PK)
- document_id: UUID (FK)
- actor_id: UUID (FK → users.id)
- action: ApprovalAction (VERIFIED | APPROVED | REJECTED | REQUEST_REVISION | TRANSFERRED)
- comment: str | None
- step_index: int
- created_at: datetime
```

#### `app/models/enums.py`
```
- DocumentStatus: PENDING_AI, PENDING_REVIEW, ROUTED_STEP_X, PROCESSING_CLAIMED,
                  APPROVED_FINAL, REJECTED, INVALID_IMAGE_REJECTED, NEEDS_UPDATE
- ApprovalAction: VERIFIED, APPROVED, REJECTED, REQUEST_REVISION, TRANSFERRED
- UserRole: STUDENT, STAFF, APPROVER, ADMIN
- DepartmentType: OFFICE, FACULTY
```

---

### 3.2 Backend — Services

#### `app/services/department_service.py`
- `create_department(payload, session)` → kiểm tra duplicate name/code, insert
- `list_departments(session, type, page, size)` → filter + paginate
- `get_department(dept_id, session)` → 404 nếu không tồn tại
- `update_department(dept_id, payload, session)` → update partial fields
- `delete_department(dept_id, session)` → kiểm tra có document active không
- `get_departments_by_ids(ids, session)` → batch lookup cho workflow validation

#### `app/services/document_type_service.py`
- `create_document_type(payload, session)` → validate + insert
- `list_document_types(session, page, size)` → paginate
- `get_document_type(id, session)` → 404 nếu không tồn tại
- `update_document_type(id, payload, session)` → update
- `update_workflow(id, steps, session)`:
  - Validate `step_order` sequential từ 0
  - Validate tất cả `dept_id` tồn tại trong DB
  - Không cho phép empty steps
  - Insert/update

#### `app/services/document_service.py`
- `get_staff_grouped_queue(session, user)` → GroupedDocumentList[] (swimlane)
  - Sort: overdue first → near_deadline → claimed_by_me → created_at
  - Filter: theo `current_dept_id == user.dept_id`
- `get_document_detail(doc_id, session, user)` → DocumentDetail với routing_history
- `get_review_history(session, user)` → audit trail của staff
- `get_admin_stats(session)` → tổng hồ sơ, pending, overdue, approved/rejected today

#### `app/services/claim_service.py`
- `claim_document(doc_id, user, session)`:
  - `SELECT FOR UPDATE` để tránh race condition
  - 409 nếu đã có người claim khác
  - Set `locked_by_id`, `locked_at`
- `unclaim_document(doc_id, user, session)`:
  - Chỉ người đang claim mới được unclaim
  - Clear `locked_by_id`, `locked_at`

#### `app/services/fsm_service.py`
- `advance_document(doc_id, action, comment, user, session)`:
  - VERIFIED: advance step_index, update current_dept_id theo workflow_steps[next]
  - APPROVED: nếu last step → status = APPROVED_FINAL
  - REJECTED: status = REJECTED, clear lock
  - REQUEST_REVISION: status = NEEDS_UPDATE, clear lock
  - TRANSFERRED: route đến dept khác
  - Ghi Approval record cho mọi action
  - Release lock sau mỗi action

---

### 3.3 Backend — API Endpoints

#### Admin Departments `/api/v1/admin/departments`
| Method | Path | Mô tả |
|--------|------|-------|
| POST | `/` | Tạo department mới |
| GET | `/` | List departments (paged, filter by type) |
| GET | `/{id}` | Chi tiết department |
| PUT | `/{id}` | Cập nhật department |
| DELETE | `/{id}` | Xóa department |

#### Public `/api/v1/departments`
| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/` | List departments (public, no auth) |

#### Admin Document Types `/api/v1/admin/document-types`
| Method | Path | Mô tả |
|--------|------|-------|
| POST | `/` | Tạo loại đơn |
| GET | `/` | List loại đơn (paged) |
| GET | `/{id}` | Chi tiết loại đơn |
| PUT | `/{id}` | Cập nhật loại đơn |
| DELETE | `/{id}` | Xóa loại đơn |
| PUT | `/{id}/workflow` | Cập nhật N-step workflow |

#### Public `/api/v1/document-types`
| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/` | List loại đơn (public) |

#### Staff Documents `/api/v1/documents`
| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/grouped` | Swimlane queue (grouped by doc_type) |
| GET | `/{id}` | Chi tiết document (staff view) |
| POST | `/{id}/claim` | Claim document (pessimistic lock) |
| DELETE | `/{id}/claim` | Unclaim document |
| POST | `/{id}/workflow-action` | Submit action (approve/reject/revision/transfer) |
| GET | `/review-history` | Audit trail của staff hiện tại |

#### Admin Stats `/api/v1/admin`
| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/stats` | System statistics |
| GET | `/users` | List all users |
| PUT | `/users/{id}/role` | Update user role |

#### Mock Integrations `/api/v1/integrations/mock`
| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/sis/student/{id}` | Mock SIS student info |
| GET | `/hrm/staff/{id}` | Mock HRM staff info |

---

### 3.4 Frontend — Admin Screens

#### `/admin/dashboard` (SCR-ADM-00)
- Bento hero metric: Tổng hồ sơ, Pending, Overdue, Approved today
- User management table: list users + role selector (shadcn Select)
- `useQuery` fetchAdminStats + fetchAdminUsers
- `useMutation` updateUserRole với toast feedback

#### `/admin/departments` (SCR-ADM-01)
- Stats bento: Tổng, OFFICE, FACULTY count
- Table với filter chips (All/OFFICE/FACULTY)
- CRUD: Create/Edit via `DepartmentFormModal`, Delete với `ConfirmDialog`
- Pagination

#### `/admin/document-types` (SCR-ADM-02)
- Card list của các loại đơn
- Mỗi card: tên, mã, SLA badge, số workflow steps
- `DocumentTypeFormModal`: tên, mã, SLA hours
- `WorkflowBuilderModal`: kéo thả thứ tự steps, chọn dept + role cho mỗi step

---

### 3.5 Frontend — Staff Screens

#### `/staff/dashboard` (SCR-STF-01) — Swimlane Dashboard
- Summary stats row: 4 KPI cards
- Filter chips theo doc_type
- Swimlane accordion: mỗi lane = 1 loại đơn, collapsible
- Document rows:
  - SLA badge: 🔴 Quá hạn / 🟡 Gần hạn / 🟢 OK
  - Claim/Unclaim button với pessimistic lock (409 conflict toast)
  - Click row → navigate `/staff/documents/{id}`
- Auto-refresh mỗi 30 giây (polling)
- `useRef hasInitialized` guard: chỉ auto-expand lần đầu, không re-expand khi poll

#### `/staff/documents/[id]` (SCR-STF-02) — Split-screen Review
- Left panel: PDF/image viewer (iframe/img)
- Right panel:
  - Document header: title, status badge, student info
  - AI confidence score display (%) với màu green/amber/red
  - Extracted data fields với per-field confidence
  - ApprovalHistoryPanel: timeline audit trail
  - Action buttons: Approve / Reject / Request Revision / Transfer
- `RejectDialog`: form comment với Zod validation (min 10 chars)
- Keyboard shortcut: Enter → focus Approve button
- `useMutation` submitWorkflowAction

#### `/staff/review` (SCR-STF-03) — Review History
- Filter chips: Tất cả / APPROVED / REJECTED / VERIFIED
- History list: colored icon circles per action type
- Pagination client-side (15 items/page)
- Empty state

---

### 3.6 Frontend — Shared Infrastructure (Dev 2)

| File | Mô tả |
|------|-------|
| `src/components/layout/TopNavBar.tsx` | Nav bar role-aware (ADMIN/STAFF/APPROVER), unified với Dev 1 |
| `src/app/admin/layout.tsx` | Layout wrapper Admin với TopNavBar |
| `src/app/staff/layout.tsx` | Layout wrapper Staff với TopNavBar |
| `src/components/ui/PaginationBar.tsx` | Pagination component |
| `src/components/ui/ConfirmDialog.tsx` | Delete confirm modal |
| `src/components/ui/FormField.tsx` | Label + input + error wrapper |
| `src/components/ui/SurfaceCard.tsx` | Card container |
| `src/components/ui/StatusBadge.tsx` | Status badge (thay bằng shadcn Badge sau này) |
| `src/services/admin.ts` | fetchAdminStats, fetchAdminUsers, updateUserRole |
| `src/services/departments.ts` | CRUD departments |
| `src/services/documentTypes.ts` | CRUD document types + workflow |

---

### 3.7 Frontend — Design System Unification (Session 2026-04-15)

Sau khi đánh giá Dev 2 frontend ban đầu dùng nhiều inline styles và custom components xấu, đã thực hiện **rewrite toàn bộ** 8 screens sang Dev 1 design system:

**Quy tắc áp dụng:**
- Tailwind color classes: `bg-surface`, `bg-surface-container-lowest`, `text-primary`, `text-on-surface-variant`
- shadcn components: `Button`, `Badge`, `Card/CardHeader/CardContent`, `Input`, `Skeleton`, `Select`, `Label`
- Font: `font-headline` (Noto Serif) cho title/số, `font-body` (Inter) cho nội dung
- Không còn `style={{ background: "var(--xxx)" }}` inline styles
- Shadow: `shadow-ambient`, `shadow-ambient-lg`
- Không 1px border — dùng tonal background layering

**Files đã rewrite:**

| File | Thay đổi chính |
|------|---------------|
| `admin/layout.tsx` | Tạo mới — TopNavBar + `bg-surface min-h-screen` |
| `staff/layout.tsx` | Tạo mới — TopNavBar + `bg-surface min-h-screen` |
| `layout/TopNavBar.tsx` | Cập nhật style thống nhất với Dev 1 TopNav |
| `admin/dashboard/page.tsx` | `bg-academic-gradient` hero, shadcn Badge/Select |
| `admin/departments/page.tsx` | shadcn Card table, filter chips |
| `admin/departments/DepartmentFormModal.tsx` | shadcn Label/Input/Select, blur overlay |
| `admin/document-types/page.tsx` | Card list với hover effects |
| `admin/document-types/DocumentTypeFormModal.tsx` | shadcn form |
| `admin/document-types/WorkflowBuilderModal.tsx` | shadcn Select, `max-h-[90vh]` |
| `staff/dashboard/page.tsx` | 4 KPI cards, swimlane với SLA badges |
| `staff/review/page.tsx` | Filter chips inline, history list với colored icons |
| `staff/documents/[id]/page.tsx` | `min-h-screen` (thay `height: 100vh`), shadcn Buttons |
| `staff/documents/[id]/ApprovalHistoryPanel.tsx` | Tailwind dot colors thay inline style vars |
| `staff/documents/[id]/RejectDialog.tsx` | shadcn Button/Label, `bg-black/40 backdrop-blur-sm` |
| `components/ui/PaginationBar.tsx` | Pure Tailwind thay `style={{ background: "var(--xxx)" }}` |

---

### 3.8 API Services (Frontend)

```
src/services/documents.ts
```
Thêm các staff functions (không có trong Dev 1):
- `fetchDocumentsGrouped()` → `GET /api/v1/documents/grouped`
- `fetchDocumentById(id)` → `GET /api/v1/documents/{id}`
- `claimDocument(id)` → `POST /api/v1/documents/{id}/claim`
- `unclaimDocument(id)` → `DELETE /api/v1/documents/{id}/claim`
- `submitWorkflowAction(id, payload)` → `POST /api/v1/documents/{id}/workflow-action`
- `fetchReviewHistory()` → `GET /api/v1/documents/review-history`

Các Dev 1 exports giữ nguyên: `fetchMyDocuments`, `fetchDocumentDetail`, `uploadDocument`

---

## 4. Database Migration

### Migration Dev 2 (`alembic/versions/0001_init.py`)

Tạo 5 tables với UUID PK:
1. `departments` — Department với type OFFICE/FACULTY
2. `document_types` — DocumentType với workflow_steps JSONB
3. `users` (stub) — Placeholder, UUID PK
4. `documents` — Document FSM với SLA, claim lock, extracted data
5. `approvals` — Audit trail

**Known Issue**: Migration Dev1 (int PK) và Migration Dev2 (UUID PK) conflict — cần merge thành 1 migration duy nhất (kế hoạch Phase 1 backend merge).

---

## 5. Testing

### Backend Tests (`apps/backend/tests/`)
- Unit tests: services (department, document_type, claim, fsm)
- Integration tests: API endpoints (admin CRUD, staff workflow)
- Fixture: async test client, in-memory DB

### Frontend Tests (`apps/frontend/src/`)
- **Vitest**: unit tests cho services, utility functions
- **Playwright**: E2E specs cho auth flow, admin CRUD, staff workflow
- Component tests cho UI components

---

## 6. Trạng thái hiện tại (2026-04-15)

### ✅ Đã hoàn thành
- Toàn bộ backend Dev 2: models, services, API endpoints
- Frontend Admin: Dashboard, Departments, Document Types
- Frontend Staff: Dashboard, Document Review, Review History
- Shared layout: TopNavBar unified, admin/staff layouts
- Design system unified với Dev 1
- Service functions cho staff endpoints

### ⚠️ Cần tiếp tục (Backend Merge Plan)
- **Migration conflict**: Cần hợp nhất migrations Dev1 (int) + Dev2 (UUID) thành 1 migration clean
- **User model UUID**: Dev1 User model dùng `int` PK, cần chuyển sang UUID
- **Duplicate document router**: `/endpoints/documents.py` (Dev1) + `/documents.py` (Dev2) cùng prefix
- **Auth dependency**: Dev1 dùng `User ORM`, Dev2 dùng `UserContext` — cần thống nhất
- **Upload API**: Dev1 upload không có `sla_deadline`, `current_dept_id` → fix sau migration
- **Admin user CRUD**: Chưa có endpoint tạo STAFF/APPROVER accounts
- **Seed data**: Chưa có script tạo data mẫu cho testing

### 📋 Tham khảo kế hoạch merge backend
Xem: `E:\Project-AI-Thuc-Chien\A20-App-057\docs\dev2-plan\backend-merge-plan.md`

---

## 7. Files quan trọng Dev 2

```
apps/backend/
├── app/
│   ├── api/v1/
│   │   ├── admin/
│   │   │   ├── departments.py     # Admin CRUD departments
│   │   │   ├── document_types.py  # Admin CRUD + workflow builder
│   │   │   └── users.py           # (CHƯA CÓ — cần tạo)
│   │   ├── documents.py           # Staff endpoints (claim, FSM, grouped)
│   │   ├── integrations.py        # Mock SIS/HRM
│   │   └── router.py              # Route registration
│   ├── core/
│   │   ├── config.py              # Pydantic settings (extended)
│   │   ├── security.py            # UserContext, require_role (Dev2)
│   │   └── logging_config.py      # Structured logging
│   ├── db/
│   │   ├── base.py                # SQLModel metadata
│   │   └── session.py             # Session factory (needs unification)
│   ├── exceptions/                # AppException hierarchy
│   ├── middleware/                 # RFC7807 error handler, CorrelationId
│   ├── models/
│   │   ├── department.py
│   │   ├── document.py
│   │   ├── document_type.py
│   │   ├── approval.py
│   │   └── enums.py
│   ├── schemas/
│   │   └── document.py            # Staff schemas (needs merge with Dev1)
│   └── services/
│       ├── department_service.py
│       ├── document_type_service.py
│       ├── document_service.py
│       ├── claim_service.py
│       └── fsm_service.py
├── alembic/versions/
│   └── 0001_init.py               # Dev2 migration (UUID PK, 5 tables)

apps/frontend/src/
├── app/
│   ├── admin/
│   │   ├── layout.tsx             # Admin layout (NEW)
│   │   ├── dashboard/page.tsx     # Stats + user management
│   │   ├── departments/           # CRUD page + modal
│   │   └── document-types/        # CRUD page + workflow builder modal
│   └── staff/
│       ├── layout.tsx             # Staff layout (NEW)
│       ├── dashboard/page.tsx     # Swimlane queue
│       ├── documents/[id]/        # Split-screen review
│       └── review/page.tsx        # Audit history
├── components/layout/
│   └── TopNavBar.tsx              # Unified nav (Admin/Staff/Approver/Student)
└── services/
    ├── admin.ts                   # Admin API calls
    ├── departments.ts             # Department CRUD
    ├── documentTypes.ts           # Document type CRUD
    └── documents.ts               # Extended: + staff functions
```

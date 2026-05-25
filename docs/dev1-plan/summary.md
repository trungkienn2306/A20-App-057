# Tóm tắt — Developer 1: Những gì đã làm

**Cập nhật lần cuối:** 2026-04-15  
**Nhánh:** `feat/dev1-mvp` (đã merge vào `feat/dev2-mvp-workflow`)

---

## Phạm vi trách nhiệm Dev 1

Dev 1 phụ trách **tầng định danh người dùng và Student Portal** trong MVP:

| Nhóm | Mô tả |
|------|-------|
| Auth & Security | JWT, RBAC, Brute-force protection |
| Upload API | Nhận file, lưu MinIO, tạo document record, đẩy Redis |
| Student Portal (FE) | Danh sách đơn, timeline, upload UI |
| E-Form động | Render form điều kiện từ `required_fields` JSON |

---

## Những gì đã implement và PASS E2E

### ✅ Backend (FastAPI)

#### Phase 0 — Infrastructure
- Docker stack: PostgreSQL 15, Redis 7, MinIO
- Alembic migration setup (async)
- `config.py` với Pydantic BaseSettings (no hardcoded secrets)
- DB session factory (`app/core/db.py`)

#### Phase 1 — Auth
- `User` model: `int` PK, email, hashed_password, `UserRole` enum (STUDENT/STAFF/APPROVER/ADMIN), `dept_id`, `is_active`
- `app/core/security.py`: `hash_password`, `verify_password`, `create_access_token`, `create_refresh_token`, `decode_token`
- `app/services/auth_service.py`: `authenticate_user`, `register_student`, `issue_token_response`
- `app/services/redis_rate_limit.py`: brute-force lockout sau 5 lần sai → 429
- `app/api/v1/endpoints/auth.py`:
  - `POST /api/v1/auth/login` → access_token + refresh_token ✅
  - `POST /api/v1/auth/refresh` → new access_token ✅
  - `POST /api/v1/auth/register` → student registration ✅
- `app/api/dependencies/auth.py`: `get_current_user` (trả `User` ORM), `require_roles`

#### Phase 2 — Document Upload & Student APIs
- `Document` model: `int` PK, `student_id` (int FK), `doc_type_id` (nullable int), `status` String, `file_url`, `file_name`, `content_type`
- `app/services/storage_service.py`: upload file → MinIO với aioboto3 (async, non-blocking)
- `app/services/queue_service.py`: push `DocumentJobPayload` vào Redis queue
- `app/api/v1/endpoints/documents.py`:
  - `POST /api/v1/documents/upload` — ⚠️ Upload hợp lệ fail 500 (bug đã ghi nhận, liên quan doc_type_id nullable + sla_deadline thiếu)
  - `GET /api/v1/documents/` — student list (paginated) ✅ (tested với seed data)
  - `GET /api/v1/documents/{id}` — student detail + ownership guard ✅
- Validation: file type (whitelist pdf/jpg/png), file size < 10MB (streaming, không đọc vào RAM)
- Alembic migrations: `001_create_users_table`, `002_create_documents_table`, `003_normalize_status`

### ✅ Frontend (Next.js 15)

#### Phase 3 — Student Portal
- `TopNav` component: nav bar với role-aware links
- `LoginForm` component: email/password form, gọi auth API
- `/student/documents/page.tsx`: danh sách hồ sơ đã nộp
- `/student/documents/[id]/page.tsx`: chi tiết + `TimelineStepper` theo workflow progress
- `/student/upload/page.tsx`: form upload file + chọn loại đơn
- `DocumentList`, `DocumentStatusCard`, `TimelineStepper`, `RoutingHistoryList` components

#### Phase 4 — Dynamic E-Form
- `/student/e-forms/[docTypeId]/page.tsx`: load `required_fields` từ API → render form động
- `DynamicEForm.tsx`: renderer với conditional logic
- `ConditionalFieldRenderer.tsx`: show/hide fields dựa trên giá trị field khác
- `form-validation.ts`: Zod schema generation từ field metadata

#### Design System (Dev 1)
- shadcn/ui components: Button, Badge, Card, Input, Skeleton, Select, Label
- Tailwind color tokens: `bg-surface`, `bg-surface-container-lowest`, `text-primary`, `text-on-surface-variant`
- Fonts: `font-headline` (Noto Serif), `font-body` (Inter)
- `bg-academic-gradient`, `shadow-ambient`
- `TopNav.tsx` (student-only version)

---

## Những gì bị Blocked / Fail

| Hạng mục | Trạng thái | Nguyên nhân |
|----------|-----------|-------------|
| Upload happy path | ❌ FAIL 500 | `doc_type_id` nullable conflict + `sla_deadline` thiếu trong schema Dev1 |
| Frontend build ban đầu | ❌ FAIL | Tailwind PostCSS plugin dùng sai package (fixed sau trong Dev2) |
| E2E UI flows | ⛔ BLOCKED | Frontend build lỗi |

---

## Bugs đã Fix (sau E2E Report)

| Bug | Fix | Commit |
|-----|-----|--------|
| Implicit commit trên GET requests | Bỏ `await session.commit()` khỏi `get_session()` | `73517e6` |
| JWT secret hardcoded default trong production | Validator kiểm tra env=production + default secret → fail startup | `3feb024` |
| File read toàn bộ vào RAM trước validate size | Đọc streaming, check size-so-far, raise 413 sớm | `6e9a3b1` |
| UTF-8 log_hook lỗi trên Windows (cp1252) | `sys.stdin.buffer.read()` → decode UTF-8 explicitly | `b8f7a2e` |
| Registration thiếu explicit commit | Thêm `await session.commit()` sau insert | `57be27a` |
| Document upload + tracking flow | Fix student document creation flow | `b8ca9d6` |

---

## Các files chính do Dev 1 tạo

```
apps/backend/
├── app/
│   ├── core/
│   │   ├── config.py          # Pydantic settings
│   │   ├── db.py              # Async session factory
│   │   └── security.py        # JWT + password utils
│   ├── api/
│   │   ├── dependencies/auth.py  # get_current_user, require_roles
│   │   └── v1/endpoints/
│   │       ├── auth.py        # Login, Register, Refresh
│   │       └── documents.py   # Upload, List, Detail (student)
│   ├── models/user.py         # User SQLModel (int PK)
│   ├── schemas/auth.py        # Auth request/response
│   ├── schemas/document.py    # Upload/list/detail schemas
│   └── services/
│       ├── auth_service.py    # authenticate_user, register_student
│       ├── storage_service.py # MinIO upload (aioboto3)
│       ├── queue_service.py   # Redis job publish
│       └── redis_rate_limit.py # Brute-force protection
├── alembic/versions/
│   ├── 001_create_users_table.py
│   ├── 002_create_documents_table.py
│   └── 003_normalize_documents_status_column.py

apps/frontend/src/
├── app/
│   ├── login/page.tsx
│   └── student/
│       ├── documents/
│       │   ├── page.tsx           # Danh sách hồ sơ
│       │   └── [id]/page.tsx      # Chi tiết + timeline
│       ├── upload/page.tsx        # Upload form
│       └── e-forms/[docTypeId]/page.tsx  # E-Form động
├── components/
│   ├── auth/LoginForm.tsx
│   ├── student/
│   │   ├── DocumentList.tsx
│   │   ├── DocumentStatusCard.tsx
│   │   ├── TimelineStepper.tsx
│   │   └── DocumentUploadForm.tsx
│   └── forms/
│       ├── DynamicEForm.tsx
│       └── ConditionalFieldRenderer.tsx
└── services/
    ├── auth.ts
    └── documents.ts (student endpoints)
```

---

## Các điểm cần Dev 2 giải quyết (identified by Dev 1)

1. **UUID mismatch**: Dev1 dùng `int` PK cho users/documents, Dev2 yêu cầu UUID
2. **`sla_deadline`**: Dev1 upload không tính SLA (vì không có doc_type metadata)
3. **`current_dept_id`**: Dev1 không set dept khi upload (bắt đầu workflow từ bước 0)
4. **Migration conflict**: 3 migrations Dev1 + 1 migration Dev2 — cần hợp nhất
5. **Duplicate document router**: Dev1 `/api/v1/endpoints/documents.py` + Dev2 `/api/v1/documents.py` cùng prefix

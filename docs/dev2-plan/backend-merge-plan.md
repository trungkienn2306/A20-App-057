# Kế hoạch Merge Backend: Dev 1 + Dev 2

**Ngày lập:** 2026-04-15  
**Trạng thái:** ⏳ Chờ phê duyệt  
**Phân tích bởi:** Planner Agent (dựa trên toàn bộ codebase)

---

## Mục tiêu

Hợp nhất backend Dev 1 (auth/upload/student) và Dev 2 (admin/staff/workflow) thành một hệ thống hoàn chỉnh với:
- Một migration duy nhất (UUID PK cho tất cả tables)
- Một document router duy nhất
- Một DB session factory duy nhất
- Auth dependencies thống nhất
- Upload API tương thích với workflow (sla_deadline, current_dept_id)

---

## Vấn đề cần giải quyết

### 🔴 CRITICAL

| # | Vấn đề | Nguồn gốc |
|---|--------|-----------|
| 1 | **int vs UUID PK**: Dev1 dùng `int`, Dev2 dùng `UUID` cho users/documents | Dev1 models |
| 2 | **Duplicate DB session**: `app.core.db` (Dev1) vs `app.db.session` (Dev2) | Cả 2 |
| 3 | **Duplicate document router**: `/endpoints/documents.py` + `/documents.py` cùng `/api/v1/documents` | Cả 2 |
| 4 | **Migration conflict**: Dev1 chain (3 migrations, int PK) + Dev2 (0001, UUID PK), cả 2 `down_revision=None` | Cả 2 |

### 🟡 HIGH

| # | Vấn đề | Nguồn gốc |
|---|--------|-----------|
| 5 | **Duplicate Auth dependency**: Dev1 trả `User ORM`, Dev2 trả `UserContext` | Cả 2 |
| 6 | **Upload API thiếu**: `sla_deadline`, `current_dept_id`, `current_step_index` | Dev1 upload |
| 7 | **JWT encode UUID**: Dev1 encode `user_id` là `int`, Dev2 cần `UUID` | Dev1 JWT |
| 8 | **Duplicate enums**: `UserRole`, `UserStatus` defined ở cả `models/user.py` và `models/enums.py` | Dev1 + Dev2 |

### 🟠 MEDIUM

| # | Vấn đề | Nguồn gốc |
|---|--------|-----------|
| 9 | **Config attribute names**: `database_url` (Dev1) vs `DATABASE_URL` (Dev2 session) | Cả 2 |
| 10 | **Missing admin user CRUD**: Không có cách tạo STAFF/APPROVER accounts | Thiếu |
| 11 | **Missing seed data**: Không có data mẫu cho testing | Thiếu |
| 12 | **Missing E-Form backend**: `POST /documents/e-form` chưa có | Thiếu |

---

## Kế hoạch thực hiện

### PHASE 1: Database Schema Unification

**Mục tiêu**: Một migration duy nhất, UUID cho tất cả.

#### 1.1 Hợp nhất migrations
- **XÓA**: `alembic/versions/001_create_users_table.py`
- **XÓA**: `alembic/versions/002_create_documents_table.py`
- **XÓA**: `alembic/versions/003_normalize_documents_status_column.py`
- **SỬA** `alembic/versions/0001_init.py`:
  - Thêm vào bảng `users`: `hashed_password`, `status` (UserStatus enum), `student_id`, `is_active`, `updated_at`, `last_login_at`, FK `dept_id → departments.id`
  - Thêm vào bảng `documents`: `file_name`, `file_size`, `content_type`, `updated_at`
  - Tạo enum PostgreSQL `userstatus` (ACTIVE, INACTIVE, LOCKED)

#### 1.2 Thống nhất User Model (`app/models/user.py`)
```python
# Thay đổi:
id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
dept_id: Optional[uuid.UUID] = Field(foreign_key="departments.id")
# Xóa duplicate UserRole, UserStatus → import từ enums.py
```

#### 1.3 Thêm UserStatus vào enums (`app/models/enums.py`)
```python
class UserStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    LOCKED = "LOCKED"
```

#### 1.4 Thêm `updated_at` vào Document model

---

### PHASE 2: Infrastructure Unification

**Mục tiêu**: Một DB session, một auth dependency.

#### 2.1 Merge DB sessions
`app/db/session.py` → chuyển thành re-export:
```python
from app.core.db import get_session  # re-export only
__all__ = ["get_session"]
```

Hoặc: Cập nhật tất cả Dev2 files đổi import:
- `app/api/v1/admin/departments.py`
- `app/api/v1/admin/document_types.py`
- `app/api/v1/documents.py`

#### 2.2 JWT → UUID
Cập nhật `app/core/security.py`:
```python
def create_access_token(user_id: uuid.UUID, ...) -> str:
    # encode str(user_id) → UUID string trong sub
```

Cập nhật `app/api/dependencies/auth.py`:
```python
user_id = uuid.UUID(payload["sub"])  # thay int(payload["sub"])
```

Cập nhật `app/services/auth_service.py`:
- `register_student` → trả `user.id` là UUID
- `authenticate_user` → parse UUID

Cập nhật `app/api/v1/endpoints/auth.py`:
- `user_id = uuid.UUID(user_id_str)` thay `int(user_id_str)`

---

### PHASE 3: Merge Document Endpoints

**Mục tiêu**: Một router duy nhất `/api/v1/documents`.

#### 3.1 Merge vào `app/api/v1/documents.py` (Dev2 file)
Thêm endpoints từ Dev1 vào file Dev2:

| Endpoint | Từ | Logic |
|----------|-----|-------|
| `POST /upload` | Dev1 | Giữ nguyên + fix UUID + tính sla_deadline |
| `GET /` | Dev1 | Student list (paginated, ownership check) |
| `GET /grouped` | Dev2 | Staff swimlane |
| `GET /{id}` | **Merge** | Role-based: STUDENT → ownership; STAFF → dept check |
| `POST /{id}/claim` | Dev2 | Giữ nguyên |
| `DELETE /{id}/claim` | Dev2 | Giữ nguyên |
| `POST /{id}/workflow-action` | Dev2 | Giữ nguyên |
| `GET /review-history` | Dev2 | Giữ nguyên |

#### 3.2 Fix Upload cho UUID + Workflow
```python
@router.post("/upload")
async def upload_document(...):
    # 1. Validate file
    # 2. Upload MinIO (giữ nguyên)
    # 3. If doc_type_id: lookup DocumentType → sla_deadline = now + sla_hours
    # 4. current_dept_id = workflow_steps[0].dept_id (nếu có)
    # 5. Create Document với UUID id, student_id = user.id (UUID)
    # 6. Enqueue Redis với UUID payload
    # 7. Return 202
```

#### 3.3 XÓA `app/api/v1/endpoints/documents.py` (Dev1 file)

#### 3.4 Fix Queue Service cho UUID
```python
# app/services/queue_service.py
class DocumentJobPayload:
    document_id: uuid.UUID  # thay int
    student_id: uuid.UUID   # thay int
    # serialize: str(uuid) trong to_dict()
```

#### 3.5 Fix Storage Service cho UUID
```python
# app/services/storage_service.py
def _generate_object_key(student_id: uuid.UUID, ...) -> str:
    return f"documents/{student_id}/{filename}"
```

---

### PHASE 4: Router Registration Cleanup

#### 4.1 Cập nhật `app/main.py`
```python
# XÓA:
# from app.api.v1.endpoints import documents as documents_router
# app.include_router(documents_router.router, ...)

# GIỮ:
from app.api.v1.endpoints import auth as auth_router
app.include_router(auth_router.router, prefix="/api/v1/auth")

from app.api.v1.router import router
app.include_router(router)
```

#### 4.2 Cập nhật `app/api/v1/router.py`
- `doc_router` = merged router (có cả upload + staff endpoints)

---

### PHASE 5: Fill Missing Features

#### 5.1 Admin User CRUD (TẠO MỚI)

**`app/api/v1/admin/users.py`**:
```
GET  /api/v1/admin/users        → List all users (paged)
POST /api/v1/admin/users        → Create STAFF/APPROVER account
GET  /api/v1/admin/users/{id}   → User detail
PUT  /api/v1/admin/users/{id}   → Update user (role, dept_id, is_active)
```

**`app/schemas/user.py`**:
- `UserCreate`: email, password, full_name, role (STAFF|APPROVER), dept_id
- `UserRead`: id, email, full_name, role, dept_id, is_active, created_at
- `UserUpdate`: role, dept_id, is_active (partial)

**`app/services/user_service.py`**:
- `create_staff_user(payload, session)`: hash password, insert, assign dept
- `list_users(session, page, size, role_filter)`: paginate + filter
- `update_user(user_id, payload, session)`: partial update

#### 5.2 Seed Data Script (TẠO MỚI)

**`scripts/seed_data.py`**:
```python
# Tạo:
# - 4 departments: Phòng Đào tạo, Phòng CTSV, Khoa CNTT, Khoa Kinh tế
# - 3 document_types với workflow_steps:
#   + "Đơn xin nghỉ học" (2 steps: CTSV STAFF → CTSV APPROVER)
#   + "Xác nhận sinh viên" (1 step: Đào tạo STAFF)
#   + "Khiếu nại điểm" (3 steps: Khoa STAFF → Khoa APPROVER → Đào tạo APPROVER)
# - Test users: 1 admin, 2 staff, 1 approver, 2 students
```

#### 5.3 E-Form Submit Endpoint (TẠO MỚI)
```
POST /api/v1/documents/e-form
Body: { doc_type_id: UUID, form_data: dict }
```
- Không cần file upload
- Tạo Document record trực tiếp với extracted_data = form_data
- Status = PENDING_REVIEW (bỏ qua PENDING_AI vì không có file)

---

### PHASE 6: Testing & Validation

#### Checklist Definition of Done

- [ ] DB reset + `alembic upgrade head` thành công
- [ ] `POST /api/v1/auth/register` trả UUID user_id
- [ ] `POST /api/v1/auth/login` trả access_token với UUID sub
- [ ] `POST /api/v1/documents/upload` trả `document_id: UUID` + 202
- [ ] Document record có `sla_deadline` và `current_dept_id` đúng
- [ ] `GET /api/v1/documents/grouped` trả swimlane cho staff
- [ ] `POST /api/v1/documents/{id}/claim` set locked_by_id
- [ ] `POST /api/v1/documents/{id}/workflow-action` APPROVED → APPROVED_FINAL (last step)
- [ ] Admin CRUD departments: create, list, update, delete
- [ ] Admin CRUD document-types + workflow builder
- [ ] Seed data script chạy trên DB sạch
- [ ] Backend khởi động không lỗi

---

## Thứ tự thực hiện

```
Phase 1 (Schema) → Phase 2 (Infra) → Phase 3 (API Merge) 
    → Phase 4 (Cleanup) → Phase 5 (New Features) → Phase 6 (Testing)
```

**Ưu tiên**: Phase 1 + 2 + 3 phải hoàn thành trước để hệ thống chạy được E2E.

---

## Files cần tạo/sửa/xóa

### TẠO MỚI (4 files)
| File | Mục đích |
|------|----------|
| `app/api/v1/admin/users.py` | Admin user management API |
| `app/schemas/user.py` | User CRUD schemas |
| `app/services/user_service.py` | User CRUD service |
| `scripts/seed_data.py` | Seed departments, doc_types, users |

### SỬA (19 files)
| File | Thay đổi chính |
|------|---------------|
| `app/models/user.py` | int→UUID PK, xóa duplicate enums |
| `app/models/document.py` | Thêm `updated_at` |
| `app/models/enums.py` | Thêm `UserStatus` |
| `app/models/__init__.py` | Export đầy đủ |
| `app/core/security.py` | JWT UUID support |
| `app/api/dependencies/auth.py` | Parse UUID |
| `app/api/v1/endpoints/auth.py` | UUID user_id |
| `app/api/v1/documents.py` | Merge upload + staff endpoints |
| `app/api/v1/router.py` | Cập nhật imports |
| `app/api/v1/admin/departments.py` | Import session từ `core.db` |
| `app/api/v1/admin/document_types.py` | Import session từ `core.db`, thêm public detail |
| `app/schemas/document.py` | UUID types, xóa duplicates |
| `app/schemas/auth.py` | `user_id: UUID` |
| `app/services/auth_service.py` | UUID user.id |
| `app/services/queue_service.py` | UUID payload |
| `app/services/storage_service.py` | UUID student_id |
| `app/main.py` | Xóa duplicate document router |
| `alembic/versions/0001_init.py` | Bổ sung columns users, documents |
| `app/db/session.py` | Re-export từ `core.db` |

### XÓA (4 files)
| File | Lý do |
|------|-------|
| `alembic/versions/001_create_users_table.py` | Replaced by unified 0001 |
| `alembic/versions/002_create_documents_table.py` | Replaced by unified 0001 |
| `alembic/versions/003_normalize_documents_status_column.py` | No longer needed |
| `app/api/v1/endpoints/documents.py` | Merged into `app/api/v1/documents.py` |

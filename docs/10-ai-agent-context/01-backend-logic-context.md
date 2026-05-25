# AI20K-013: Backend Architecture & Logic Context (For AI Agents)

> [!IMPORTANT]
> **TO ALL AI CODING AGENTS (Cursor, Copilot, Claude, Gemini, etc.):**
> Tài liệu này mô tả **chính xác** kiến trúc và logic nghiệp vụ phía Backend. Đọc kỹ trước khi viết code.
> 1. **KHÔNG tự ý implement AI:** Chức năng OCR, AI Classify, Fraud Detection = **MOCK DATA**. Giữ nguyên. Không gọi OpenAI/Claude/Gemini.
> 2. **Kiểm tra Mục 7** trước khi viết: Xem tính năng nào Done/Undone.
> 3. **Tham chiếu chéo:** Frontend logic → `02-frontend-logic-context.md`, API contract → `03-integration-status-context.md`.
> 4. **AI AGENT INSTRUCTION:** Bắt buộc phải QUAN SÁT VÀ REVIEW lại code hiện tại ở các chức năng/màn hình khác trong quá trình làm việc. Nếu thấy code cũ có lỗi, vi phạm kiến trúc hoặc cần nâng cấp để đồng bộ với tính năng mới, NHẤT ĐỊNH PHẢI CHỦ ĐỘNG SỬA LẠI (Review code và sửa) thay vì chỉ chăm chăm code mỗi tính năng được giao.

---

## 1. Technology Stack & Project Structure

### 1.1 Stack
- **Framework:** FastAPI (Python 3.12+, Async I/O)
- **ORM:** SQLAlchemy 2.0 (Async) + SQLModel
- **Database:** PostgreSQL 15
- **Cache/Queue:** Redis 7 (chuẩn bị cho Celery Worker)
- **Object Storage:** MinIO/S3 (file ảnh/PDF, KHÔNG lưu binary trong DB)
- **Auth:** JWT Bearer token, `passlib[bcrypt]`

### 1.2 Cấu trúc File Thực Tế
```
apps/backend/app/
├── main.py                 # FastAPI app factory
├── core/
│   ├── config.py           # Pydantic Settings (env vars)
│   ├── db.py               # AsyncSession dependency
│   ├── security.py         # JWT encode/decode, get_current_user
│   └── logging_config.py   # Structured logger
├── middleware/
│   ├── correlation_id.py   # X-Request-ID per request
│   └── error_handler.py    # Global exception → JSON normalizer
├── models/                 # SQLModel table definitions
│   ├── enums.py            # DocumentStatus, UserRole, ApprovalAction, DepartmentType
│   ├── user.py             # User table
│   ├── department.py       # Department table
│   ├── document_type.py    # DocumentType table (workflow_steps, form_schema)
│   ├── document.py         # Document table (FSM state, SLA, AI data)
│   └── approval.py         # Approval audit trail
├── schemas/                # Pydantic request/response DTOs
│   ├── auth.py
│   ├── user.py
│   ├── department.py
│   ├── document_type.py
│   ├── document.py         # DocumentDetail, GroupedDocumentList, EFormSubmitRequest
│   ├── stats.py
│   └── common.py           # PaginatedResponse[T]
├── services/               # Business logic layer
│   ├── auth_guard.py       # ★ Centralized IDOR + FSM access guards (§8.3)
│   ├── auth_service.py
│   ├── user_service.py     # dept_id binding validation
│   ├── department_service.py
│   ├── document_type_service.py  # workflow FK validation
│   ├── document_service.py # Queue retrieval, SLA calc, upload
│   ├── fsm_service.py      # ★ FSM Approval Engine (core)
│   ├── claim_service.py    # Pessimistic lock (claim/unclaim)
│   ├── form_validator_service.py  # ★ form_data vs form_schema validation
│   ├── notification_service.py    # ★ Stub: log-only, ready for SMTP/FCM
│   ├── queue_service.py    # Redis job enqueue (AI Worker ready)
│   ├── storage_service.py  # MinIO/S3 upload/download
│   └── redis_rate_limit.py
├── api/v1/
│   ├── router.py           # Gom tất cả sub-routers
│   ├── endpoints/auth.py   # POST /auth/login
│   ├── documents.py        # ★ Documents CRUD + FSM actions
│   ├── integrations.py     # Mock SIS/ERP endpoint
│   └── admin/
│       ├── departments.py  # Admin CRUD Departments
│       ├── document_types.py  # Admin CRUD DocumentTypes
│       ├── users.py        # Admin CRUD Users
│       └── stats.py        # Dashboard thống kê
└── exceptions/
    ├── base.py             # AppException base class
    └── domain.py           # CommentRequired, Forbidden, NotFound, ...
```

---

## 2. Middleware Pipeline (Request Lifecycle)

Mọi HTTP request đi qua đúng thứ tự:
```
Client → CORS → Correlation-ID → Error Handler → Auth (JWT) → Router → Service → DB
```

1. **CORS Middleware** — Cho phép `http://localhost:3000` cross-origin.
2. **Correlation-ID** — Gắn UUID `X-Request-ID` cho mỗi request (tracing).
3. **Global Error Handler** — Bắt TẤT CẢ exceptions, normalize thành JSON:
```json
{
  "error_code": "RESOURCE_ALREADY_CLAIMED",
  "message": "Hồ sơ đã được nhận bởi người khác",
  "status_code": 409,
  "timestamp": "2026-04-15T14:00:00Z"
}
```
4. **JWT Auth** — `Depends(get_current_user)` → decode token, inject `UserContext(id, role, dept_id)`.

---

## 3. Domain Enums (Giá trị hằng số)

### 3.1 `UserRole` & Department Binding

> [!IMPORTANT]
> **Quy tắc gắn phòng ban (Department Binding):**
> - `STAFF` và `APPROVER` **BẮT BUỘC** phải có `dept_id` (FK → `departments`). Backend reject nếu tạo mới mà thiếu.
> - `STUDENT` và `ADMIN` có `dept_id = null`.
> - `dept_id` xác định **phạm vi thẩm quyền** — Staff/Approver chỉ nhìn thấy và thao tác được trên những đơn đang nằm tại phòng ban của mình (`documents.current_dept_id == user.dept_id`).

| Value | `dept_id` | Phạm vi | Mô tả |
|---|---|---|---|
| `STUDENT` | `null` | Đơn của mình (`student_id`) | Nộp đơn, xem đơn của mình |
| `STAFF` | **BẮT BUỘC** | `current_dept_id == dept_id` | Nhận (claim) và xử lý đơn trong phòng ban mình |
| `APPROVER` | **BẮT BUỘC** | `current_dept_id == dept_id` | Phê duyệt/từ chối đơn đang ở phòng ban mình |
| `ADMIN` | `null` | Toàn hệ thống | Quản lý cấu hình, không trực tiếp duyệt đơn |

### 3.2 `DocumentStatus` (FSM States)
| State | Nhóm | Mô tả |
|---|---|---|
| `SUBMITTED` | Khởi tạo | SV vừa nộp qua E-Form (Luồng EFORM) |
| `PENDING_AI` | Khởi tạo | SV upload ảnh, chờ AI Worker (Luồng SCAN) |
| `PENDING_REVIEW_MANUAL` | Khởi tạo | AI confidence < 80%, cần Staff gán tay |
| `ROUTED_STEP_0..9` | Đang xử lý | Đơn đang ở bước N trong workflow |
| `PROCESSING` | Đang xử lý | Staff đã claim, đang làm việc |
| `NEEDS_UPDATE` | Chờ SV | Staff yêu cầu SV bổ sung thông tin |
| `APPROVED_FINAL` | Terminal ✅ | Đơn được duyệt hoàn toàn |
| `REJECTED` | Terminal ❌ | Đơn bị từ chối |
| `INVALID_IMAGE_REJECTED` | Terminal ❌ | Ảnh quá mờ, AI không đọc được |

### 3.3 `ApprovalAction` (Hành động của Staff/Approver)
| Action | Comment bắt buộc? | Kết quả |
|---|---|---|
| `APPROVED` / `VERIFIED` | ❌ | FSM chuyển bước tiếp hoặc `APPROVED_FINAL` |
| `REJECTED` | ✅ BẮT BUỘC | Terminal state |
| `REQUEST_REVISION` | ✅ BẮT BUỘC | → `NEEDS_UPDATE`, trả về SV |
| `TRANSFERRED` | ✅ | Chuyển sang phòng ban khác (thủ công) |

### 3.4 `DepartmentType`
`OFFICE` (Phòng ban) | `FACULTY` (Khoa)

---

## 4. FSM Approval Engine (`fsm_service.py`)

> [!IMPORTANT]
> Đây là **lõi nghiệp vụ quan trọng nhất** của hệ thống. KHÔNG được phép viết lại, chỉ được mở rộng.

### 4.1 Quy tắc Bắt buộc
1. **Department-Scoped Access (CORE RULE):** Staff/Approver CHỈ xử lý đơn có `doc.current_dept_id == actor.dept_id`. Đây là quy tắc bảo mật quan trọng nhất — đơn ở Phòng Đào Tạo thì CHỈ nhân viên Phòng Đào Tạo mới thấy và thao tác được. Vi phạm → `ForbiddenException` (403).
2. **Role-Step Matching:** Mỗi bước trong `workflow_steps` quy định `role` (STAFF hoặc APPROVER). Backend PHẢI kiểm tra `actor.role` khớp với `workflow_steps[current_step_index].role`. Nhân viên STAFF không được duyệt bước APPROVER và ngược lại.
3. **Mandatory Comment:** `REJECTED` và `REQUEST_REVISION` bắt buộc có `comment`. Thiếu → `CommentRequiredException`.
4. **Immutable Audit:** Mọi action tạo 1 row `Approval` kèm `step_index`, `dept_id`, `previous_status`, `new_status` — KHÔNG BAO GIỜ xóa/sửa.
5. **Unlock on transition:** Khi FSM chuyển trạng thái → always set `locked_by_id = None`, `locked_at = None`.
6. **Workflow FK Validation:** Khi Admin lưu `workflow_steps`, backend PHẢI kiểm tra mọi `dept_id` tồn tại trong bảng `departments`.

### 4.2 Thuật toán N-Step Routing (APPROVE)
```python
# Khi Staff/Approver bấm APPROVE:
workflow_steps = doc_type.workflow_steps  # JSON array [{dept_id, role, on_reject}, ...]
next_index = doc.current_step_index + 1

if next_index < len(workflow_steps):
    # Còn bước tiếp → chuyển sang phòng ban mới
    doc.current_step_index = next_index
    doc.current_dept_id = workflow_steps[next_index]["dept_id"]
    doc.status = f"ROUTED_STEP_{next_index}"
    doc.locked_by_id = None
else:
    # Đây là bước cuối → hoàn thành
    doc.status = "APPROVED_FINAL"
    doc.locked_by_id = None
```

### 4.3 Thuật toán Rejection Routing (REJECT — Cấu hình động)

> [!IMPORTANT]
> **Đây là logic mới.** Khi Staff/Approver reject, FSM đọc `on_reject` config từ bước hiện tại để quyết định đơn đi đâu, thay vì luôn set `REJECTED` (terminal).

```python
# Khi Staff/Approver bấm REJECT:
current_step = workflow_steps[doc.current_step_index]
on_reject = current_step.get("on_reject", {"action": "TERMINAL_REJECT"})
# ↑ Mặc định TERMINAL_REJECT nếu Admin chưa cấu hình (tương thích ngược)

match on_reject["action"]:

    case "RETURN_TO_STUDENT":
        # Trả về SV để bổ sung — giữ nguyên step_index hiện tại
        doc.status = "NEEDS_UPDATE"
        doc.locked_by_id = None
        # → SV sửa đơn → hệ thống tự route lại về step hiện tại

    case "ROUTE_TO_STEP":
        # Quay về bước trước đó (ví dụ: BGH reject → quay về Phòng ĐT)
        target_index = on_reject["target_step_index"]
        assert target_index < doc.current_step_index  # Không được nhảy tới!
        doc.current_step_index = target_index
        doc.current_dept_id = workflow_steps[target_index]["dept_id"]
        doc.status = f"ROUTED_STEP_{target_index}"
        doc.locked_by_id = None
        # → Staff phòng ban đích sẽ thấy đơn trên Dashboard kèm lý do reject

    case "ROUTE_TO_DEPT":
        # Gửi đến phòng ban cụ thể (không nằm trong workflow gốc)
        doc.current_dept_id = on_reject["target_dept_id"]
        doc.status = "PROCESSING"
        doc.locked_by_id = None
        # → Staff phòng ban đích tiếp nhận, xử lý, thông báo SV

    case "TERMINAL_REJECT":
        # Từ chối hoàn toàn — đơn kết thúc vĩnh viễn
        doc.status = "REJECTED"
        doc.locked_by_id = None

# LUÔN tạo Approval audit row ghi lại action + comment + on_reject result
create_approval(
    document_id=doc.id,
    actor_id=actor.id,
    action="REJECTED",
    step_index=doc.current_step_index,  # Bước reject xảy ra
    dept_id=actor.dept_id,
    comment=payload.comment,            # BẮT BUỘC
    previous_status=old_status,
    new_status=doc.status,
)
```

### 4.4 Trạng thái cho phép Action
Chỉ các trạng thái sau mới cho phép Staff tác động:
```python
_ACTIONABLE_STATUSES = {
    PENDING_REVIEW_MANUAL, PROCESSING, NEEDS_UPDATE,
    ROUTED_STEP_0 ... ROUTED_STEP_9
}
```
Đơn ở trạng thái `APPROVED_FINAL`, `REJECTED`, `PENDING_AI` → KHÔNG cho phép action.

---

## 5. Kiến trúc Ba Luồng Nộp Đơn (Triple Submission)

> [!IMPORTANT]
> Hệ thống hỗ trợ **3 luồng nộp đơn**, KHÔNG loại bỏ luồng nào.
> Admin kiểm soát luồng nào được phép qua `document_types.allow_scan` và `document_types.allow_eform`.

### 5.1 Luồng SCAN — `POST /api/v1/documents/upload` (chỉ upload ảnh)
```
SV upload ảnh/PDF → S3 → Document(status=PENDING_AI, submission_type=SCAN) → Redis Queue → AI Worker
```
- Populate: `file_url`, `ocr_raw_text`, `extracted_data`, `ai_confidence`
- `form_data` = null
- Khi AI xong: auto-route vào `ROUTED_STEP_0` nếu confidence ≥ 0.8

### 5.2 Luồng EFORM — `POST /api/v1/documents/e-form` (chỉ điền form)
```
SV điền Dynamic Form → Backend validate form_data vs form_schema → Document(status=ROUTED_STEP_0, submission_type=EFORM) → Auto-route ngay
```
- Populate: `form_data`
- `file_url` = null, AI columns = null
- Sau validate thành công → tự động `ROUTED_STEP_0`, `current_dept_id = workflow_steps[0].dept_id`
- **KHÔNG qua hàng đợi AI** (không có file để OCR)

### 5.3 Luồng FULL — `POST /api/v1/documents/upload` (điền form + upload ảnh)
```
SV điền form VÀ upload ảnh → Backend parse `form_data` JSON + validate theo `form_schema` + upload S3 → Document(status=PENDING_AI, submission_type=FULL) → Redis Queue → AI Worker
```
- Populate: `form_data` **VÀ** `file_url` + AI columns
- Đây là luồng đầy đủ nhất: dữ liệu form giúp Staff xử lý nhanh, ảnh scan cho AI OCR xác minh
- Khi AI xong: auto-route tương tự luồng SCAN

### 5.4 Sau khi tạo, cả 3 luồng hợp nhất vào cùng 1 Workflow:
```
PENDING_AI / SUBMITTED → ROUTED_STEP_0 → PROCESSING → ROUTED_STEP_1 → ... → APPROVED_FINAL
                            ↑                                                    ↑
                     workflow_steps[0].dept_id                            Bước cuối cùng
```
Admin cấu hình workflow CHỈ 1 LẦN cho mỗi loại đơn — áp dụng cho cả 3 luồng.

---

## 6. Claim & SLA Service

### 6.1 Pessimistic Locking (`claim_service.py`)
- **Claim:** `POST /documents/{id}/claim` → set `locked_by_id`, `locked_at`, status → `PROCESSING`.
- **Unclaim:** `DELETE /documents/{id}/claim` → clear lock fields.
- **Race condition:** Nếu `locked_by_id != null && locked_by_id != actor_id` → HTTP `409 Conflict`.

### 6.2 SLA Calculation (`document_service.py`)
Tính **on-the-fly** tại thời điểm query (KHÔNG dùng Cronjob):
```python
sla_deadline = doc.created_at + timedelta(hours=doc_type.sla_hours)
is_overdue = sla_deadline < datetime.now(timezone.utc)
is_near_deadline = (sla_deadline - now) < timedelta(hours=4) and not is_overdue
```
Backend trả sẵn `is_overdue` và `is_near_deadline` trong DTO → Frontend chỉ render, không tính toán.

### 6.3 Grouped Query (Swimlane Dashboard)
```sql
SELECT * FROM documents
WHERE current_dept_id = :staff_dept_id
  AND status NOT IN ('APPROVED_FINAL', 'REJECTED')
ORDER BY sla_deadline ASC
-- Sử dụng Composite B-Tree Index: (current_dept_id, status, sla_deadline)
```
Kết quả group theo `doc_type_id` trả về `GroupedDocumentList[]`.

---

## 7. API Endpoints — Danh sách Đầy Đủ

> **Cập nhật:** 2026-04-16. Tất cả paths đã được xác minh từ code thực tế.

### 7.1 Auth
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `POST` | `/api/v1/auth/login` | ❌ Public | `endpoints/auth.py` |

### 7.2 Departments
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `GET` | `/api/v1/departments` | ❌ Public | `admin/departments.py` |
| `GET` | `/api/v1/departments/{id}` | ❌ Public | `admin/departments.py` |
| `POST` | `/api/v1/admin/departments` | 🔐 ADMIN | `admin/departments.py` |
| `PUT` | `/api/v1/admin/departments/{id}` | 🔐 ADMIN | `admin/departments.py` |
| `DELETE` | `/api/v1/admin/departments/{id}` | 🔐 ADMIN | `admin/departments.py` |

### 7.3 Document Types
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `GET` | `/api/v1/document-types` | ❌ Public | `admin/document_types.py` (public_router) |
| `GET` | `/api/v1/admin/document-types` | 🔐 ADMIN | `admin/document_types.py` |
| `GET` | `/api/v1/admin/document-types/{id}` | 🔐 ADMIN | `admin/document_types.py` |
| `POST` | `/api/v1/admin/document-types` | 🔐 ADMIN | `admin/document_types.py` |
| `PUT` | `/api/v1/admin/document-types/{id}` | 🔐 ADMIN | `admin/document_types.py` |
| `PUT` | `/api/v1/admin/document-types/{id}/workflow` | 🔐 ADMIN | `admin/document_types.py` |

> ⚠️ **Không có** `DELETE /admin/document-types` — chưa implement (dùng `is_active=false` thay thế).

### 7.4 Users (Admin)
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `GET` | `/api/v1/admin/users` | 🔐 ADMIN | `admin/users.py` |
| `GET` | `/api/v1/admin/users/{id}` | 🔐 ADMIN | `admin/users.py` |
| `POST` | `/api/v1/admin/users` | 🔐 ADMIN | `admin/users.py` |
| `PUT` | `/api/v1/admin/users/{id}` | 🔐 ADMIN | `admin/users.py` |

### 7.5 Documents — Student
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `POST` | `/api/v1/documents/upload` | 🔐 STUDENT only | `documents.py` |
| `POST` | `/api/v1/documents/e-form` | 🔐 STUDENT only | `documents.py` |
| `GET` | `/api/v1/documents/e-form/schema/{doc_type_id}` | 🔐 Any authenticated | `documents.py` |
| `GET` | `/api/v1/documents/my` | 🔐 Any authenticated | `documents.py` |

### 7.6 Documents — Staff & Approver
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `GET` | `/api/v1/documents/grouped` | 🔐 STAFF/APPROVER/ADMIN | `documents.py` |
| `GET` | `/api/v1/documents/review-history` | 🔐 STAFF/APPROVER/ADMIN | `documents.py` |
| `GET` | `/api/v1/documents/{id}` | 🔐 Any authenticated (IDOR-gated) | `documents.py` |
| `POST` | `/api/v1/documents/{id}/claim` | 🔐 STAFF/APPROVER/ADMIN | `documents.py` |
| `DELETE` | `/api/v1/documents/{id}/claim` | 🔐 STAFF/APPROVER/ADMIN (lock owner only) | `documents.py` |
| `POST` | `/api/v1/documents/{id}/workflow-action` | 🔐 STAFF/APPROVER/ADMIN | `documents.py` |

> ⚠️ `/documents/review-history` và `/documents/grouped` phải khai báo TRƯỚC `/{id}` trong router để tránh bị FastAPI hiểu nhầm là UUID path param. Đã được đảm bảo trong code hiện tại.

### 7.7 Admin — Stats
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `GET` | `/api/v1/admin/stats` | 🔐 ADMIN | `admin/stats.py` |

### 7.8 Integrations (Mock — No Auth)
| Method | Endpoint | Auth | File |
|---|---|---|---|
| `GET` | `/api/v1/integrations/mock/student-sis/{mssv}` | ❌ Public | `integrations.py` |
| `GET` | `/api/v1/integrations/mock/staff-hrm/{staff_id}` | ❌ Public | `integrations.py` |

---

## 8. Security & Authorization — TOÀN BỘ QUY TẮC PHÂN QUYỀN

> [!CAUTION]
> **ĐÂY LÀ PHẦN QUAN TRỌNG NHẤT CỦA TOÀN BỘ HỆ THỐNG.**
> Sai phân quyền = lộ dữ liệu sinh viên, vi phạm pháp luật bảo vệ dữ liệu cá nhân.
> AI Agent **BẮT BUỘC** đọc toàn bộ section này trước khi viết BẤT KỲ endpoint nào.

### 8.1 Auth Dependency Injection — Hệ thống Guard Layer

Phân quyền được enforcement qua **FastAPI Dependencies**, KHÔNG check thủ công trong handler.

```python
# ── core/security.py ──────────────────────────────────────────────────────

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

security_scheme = HTTPBearer()

async def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Decode JWT → load User từ DB → inject vào handler."""
    payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=["HS256"])
    user = await db.get(User, payload["sub"])
    if not user or user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=401, detail="Token không hợp lệ")
    return user

def require_role(*allowed_roles: UserRole):
    """Factory: tạo dependency chỉ cho phép roles cụ thể."""
    async def _guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise ForbiddenException(
                f"Chức năng này yêu cầu vai trò: {', '.join(r.value for r in allowed_roles)}"
            )
        return user
    return _guard

def require_dept_user():
    """Guard: user PHẢI có dept_id (STAFF/APPROVER). Chặn truy cập nếu chưa gán phòng ban."""
    async def _guard(user: User = Depends(get_current_user)) -> User:
        if user.role in (UserRole.STAFF, UserRole.APPROVER) and not user.dept_id:
            raise ForbiddenException("Tài khoản chưa được gán phòng ban. Liên hệ Admin.")
        return user
    return _guard
```

### 8.2 Guard Sử dụng trong Endpoint — MẪU BẮT BUỘC

```python
# ── Pattern 1: ADMIN only ─────────────────────────────────────────────────
@router.post("/admin/departments")
async def create_dept(
    payload: DeptCreate,
    actor: User = Depends(require_role(UserRole.ADMIN)),  # ← Guard
):
    ...

# ── Pattern 2: STUDENT only (xem đơn của mình) ───────────────────────────
@router.get("/documents/my")
async def my_documents(
    actor: User = Depends(require_role(UserRole.STUDENT)),  # ← Guard
):
    # IDOR: query luôn filter student_id == actor.id
    return await doc_service.get_by_student(student_id=actor.id)

# ── Pattern 3: STAFF + APPROVER (dept-scoped) ────────────────────────────
@router.get("/documents/grouped")
async def staff_queue(
    actor: User = Depends(require_dept_user()),  # ← Guard: phải có dept_id
):
    # Query luôn filter current_dept_id == actor.dept_id
    return await doc_service.get_grouped_for_dept(dept_id=actor.dept_id)

# ── Pattern 4: Document detail (multi-role, IDOR check) ──────────────────
@router.get("/documents/{doc_id}")
async def get_document(
    doc_id: UUID,
    actor: User = Depends(get_current_user),
):
    doc = await doc_service.get_or_404(doc_id)
    enforce_document_access(actor, doc)  # ← Centralized IDOR check
    return doc
```

### 8.3 Centralized IDOR Prevention — `enforce_document_access()` + `enforce_workflow_action()`

> [!IMPORTANT]
> **MỌI endpoint truy xuất Document PHẢI gọi `enforce_document_access()`.** Không có ngoại lệ.
> **Mọi FSM action PHẢI gọi `enforce_workflow_action()`** trước khi thay đổi trạng thái.
> Cả hai hàm đặt trong `services/auth_guard.py`.

```python
# ── services/auth_guard.py (ACTUAL signatures) ────────────────────────────

def enforce_document_access(
    *,
    user: UserContext,            # UserContext(id, role, dept_id)
    document_owner_id: uuid.UUID, # doc.student_id
    current_step_dept_id: Optional[uuid.UUID],  # doc.current_dept_id
    context: str = "document",
) -> None:
    """
    IDOR check. Gọi từ document_service.get_document_detail().
    ADMIN → bypass. STUDENT → chỉ được xem đơn của mình.
    STAFF/APPROVER → chỉ xem đơn đang ở phòng ban mình
                     (terminal docs — current_dept_id=None — được phép xem).
    Raises: HTTP 403.
    """

def enforce_workflow_action(
    *,
    user: UserContext,
    doc_status: str,              # doc.status.value
    doc_locked_by_id: Optional[uuid.UUID],  # doc.locked_by_id
    workflow_steps: List[Dict[str, Any]],   # doc_type.workflow_steps
    current_step_index: int,      # doc.current_step_index
) -> None:
    """
    FSM guard. Gọi từ fsm_service.process_workflow_action().
    Check theo thứ tự ưu tiên §8.7:
      1. Actionable state — raises HTTP 422 nếu doc ở terminal state
      2. Role-step match (Anti-pattern #5) — raises HTTP 403 nếu actor.role != step.role
      3. Claim ownership — raises HTTP 409 nếu doc bị claim bởi người khác
    """
```

**Nơi gọi thực tế:**
- `enforce_document_access()` → `document_service.get_document_detail()` (line ~133)
- `enforce_workflow_action()` → `fsm_service.process_workflow_action()` (sau khi load doc_type)

### 8.4 Ma trận Phân Quyền Tổng Hợp — Quick Reference

| Endpoint | STUDENT | STAFF | APPROVER | ADMIN | IDOR Rule |
|---|---|---|---|---|---|
| `POST /auth/login` | ✅ | ✅ | ✅ | ✅ | — (public) |
| `GET /document-types` | ✅ | ✅ | ✅ | ✅ | — (public) |
| `GET /departments` | ✅ | ✅ | ✅ | ✅ | — (public) |
| `GET /integrations/mock/*` | ✅ | ✅ | ✅ | ✅ | — (public, no auth) |
| **Student only:** | | | | | |
| `POST /documents/upload` | ✅ | ❌ | ❌ | ❌ | — (require_student) |
| `POST /documents/e-form` | ✅ | ❌ | ❌ | ❌ | — (require_student) |
| **Any authenticated:** | | | | | |
| `GET /documents/e-form/schema/{id}` | ✅ | ✅ | ✅ | ✅ | — |
| `GET /documents/my` | ✅ | ✅ | ✅ | ✅ | query filters `student_id == actor.id` |
| `GET /documents/{id}` | ✅* | ✅* | ✅* | ✅ | `enforce_document_access()` |
| **Staff/Approver/Admin:** | | | | | |
| `GET /documents/grouped` | ❌ | ✅ | ✅ | ✅ | `current_dept_id == actor.dept_id` |
| `GET /documents/review-history` | ❌ | ✅ | ✅ | ✅ | `actor_id == actor.id` filter |
| `POST /documents/{id}/claim` | ❌ | ✅ | ✅ | ✅ | dept match + 409 if already claimed |
| `DELETE /documents/{id}/claim` | ❌ | ✅ | ✅ | ✅ | `locked_by_id == actor.id` only |
| `POST /documents/{id}/workflow-action` | ❌ | ✅ | ✅ | ✅ | `enforce_workflow_action()` |
| **Admin only:** | | | | | |
| `POST /admin/departments` | ❌ | ❌ | ❌ | ✅ | — |
| `POST /admin/document-types` | ❌ | ❌ | ❌ | ✅ | workflow dept FK validated |
| `POST /admin/users` | ❌ | ❌ | ❌ | ✅ | dept_id binding validated |
| `GET /admin/stats` | ❌ | ❌ | ❌ | ✅ | — |

> *\* Multi-role: mỗi role có IDOR rule riêng thông qua `enforce_document_access()`. STAFF/APPROVER terminal docs (current_dept_id=None) được phép xem.*

### 8.5 Admin User Creation — Department Binding Validation

```python
# ── services/user_service.py ──────────────────────────────────────────────

async def create_user(payload: UserCreate, db: AsyncSession) -> User:
    # ── Guard: Role cần dept_id ──────────────────────────────────────
    NEEDS_DEPT = {UserRole.STAFF, UserRole.APPROVER}
    if payload.role in NEEDS_DEPT:
        if not payload.dept_id:
            raise ValidationException(
                "Nhân viên/Approver bắt buộc phải được gán phòng ban (dept_id)"
            )
        # Validate FK dept_id tồn tại
        dept = await db.get(Department, payload.dept_id)
        if not dept:
            raise NotFoundException(f"Phòng ban {payload.dept_id} không tồn tại")
    else:
        # STUDENT/ADMIN → force null dept_id
        payload.dept_id = None

    # Tạo user bình thường
    user = User(**payload.dict())
    user.hashed_pass = hash_password(payload.password)
    db.add(user)
    await db.commit()
    return user

async def update_user(user_id: UUID, payload: UserUpdate, db: AsyncSession) -> User:
    user = await db.get(User, user_id)
    if not user:
        raise NotFoundException("User không tồn tại")

    # ── Guard: Nếu đổi role → re-validate dept binding ─────────────
    new_role = payload.role or user.role
    NEEDS_DEPT = {UserRole.STAFF, UserRole.APPROVER}
    if new_role in NEEDS_DEPT:
        new_dept = payload.dept_id or user.dept_id
        if not new_dept:
            raise ValidationException(
                "Không thể chuyển sang role STAFF/APPROVER mà không gán phòng ban"
            )
    elif payload.role and payload.role not in NEEDS_DEPT:
        # Chuyển về STUDENT/ADMIN → xóa dept_id
        user.dept_id = None

    # Tiến hành update...
```

### 8.6 Anti-Patterns — AI Agent TUYỆT ĐỐI KHÔNG ĐƯỢC LÀM

> [!WARNING]
> **Danh sách các sai lầm nghiêm trọng.** Nếu AI Agent viết code vi phạm bất kỳ điều nào, code đó sẽ bị reject ngay lập tức.

| # | Anti-Pattern ❌ | Phải Làm ✅ |
|---|---|---|
| 1 | Query `documents` không filter `student_id` cho Student | Luôn `WHERE student_id = actor.id` |
| 2 | Query `documents` không filter `current_dept_id` cho Staff | Luôn `WHERE current_dept_id = actor.dept_id` |
| 3 | Nhận `dept_id` từ query param cho Staff request | Đọc `dept_id` từ JWT token (user.dept_id) |
| 4 | Tạo STAFF/APPROVER user mà không validate `dept_id` | Raise lỗi nếu thiếu, validate FK tồn tại |
| 5 | Cho phép Staff approve bước có `role=APPROVER` | Check `actor.role == step.role` |
| 6 | Cho phép unclaim khi `locked_by_id != actor.id` | Chỉ owner mới được unclaim |
| 7 | Xóa/sửa record `Approval` sau khi tạo | `Approval` là immutable audit trail |
| 8 | Hard-code `REJECTED` khi reject thay vì đọc `on_reject` | Luôn đọc `workflow_steps[step].on_reject` |
| 9 | Cho phép action trên đơn `APPROVED_FINAL` hoặc `REJECTED` | Check `status in _ACTIONABLE_STATUSES` |
| 10 | Trả raw SQL error về client | Bắt, log, trả `AppException` chuẩn RFC 7807 |

### 8.7 Error Hierarchy

```python
# Mọi Domain Exception kế thừa từ AppException
class AppException(Exception):
    error_code: str
    status_code: int
    message: str

# Thứ tự ưu tiên check trong endpoint:
# 1. Auth (401) → 2. Role (403) → 3. IDOR (403) → 4. State (422) → 5. Conflict (409) → 6. Not Found (404)

class UnauthorizedException(AppException):           # 401 — Token hết hạn/invalid
class ForbiddenException(AppException):              # 403 — Sai role hoặc sai dept
class NotFoundException(AppException):               # 404 — Resource không tồn tại
class ResourceAlreadyClaimedException(AppException): # 409 — Đơn đã bị claim
class InvalidDocumentStateException(AppException):   # 422 — Trạng thái không cho phép action
class CommentRequiredException(AppException):        # 400 — Reject/Revision thiếu comment
class ValidationException(AppException):             # 422 — form_data không khớp form_schema
```

Global handler bắt và trả JSON chuẩn — Frontend **chỉ kiểm tra `error_code`**, không check status_code thủ công.

---

## 9. Đánh giá Tiến độ so với PRD & SRS

> **Cập nhật lần cuối:** 2026-04-16 — branch `feat/core-workflow`

### 9.1 ✅ Đã Hoàn Thiện

1. **Basic CRUD API:** Departments, DocumentTypes, Users → RESTful, phân quyền ADMIN.
2. **Core N-Step Workflow FSM:** `ROUTED_STEP_0…N` → `APPROVED_FINAL` hoạt động đầy đủ.
3. **On-reject routing §4.3:** Bốn action (`TERMINAL_REJECT`, `RETURN_TO_STUDENT`, `ROUTE_TO_STEP`, `ROUTE_TO_DEPT`) đều implemented trong `fsm_service.py`.
4. **Claim/Unclaim (F08):** `POST /documents/{id}/claim` + `DELETE /documents/{id}/claim` với 409 Conflict chuẩn RFC 7807.
5. **`enforce_document_access()` (§8.3):** Centralized IDOR prevention trong `services/auth_guard.py` — gọi từ `document_service.get_document_detail()`.
6. **`enforce_workflow_action()` (§8.3 + §8.7):** Centralized FSM guard — kiểm tra actionable state (422), role-step match / anti-pattern #5 (403), claim ownership (409) — gọi từ `fsm_service.process_workflow_action()`.
7. **`submission_type` column (P1 #1):** SCAN / EFORM / FULL — có trong model + migration `0002`.
8. **DocumentType config flags (P1 #2):** `allow_scan`, `allow_eform`, `is_active`, `description` — có trong model + migration `0002`.
9. **Form schema storage (P1 #3):** `form_schema` JSONB trong DocumentType — lưu qua `POST/PUT /admin/document-types`, trả qua `GET /e-form/schema/{id}`.
10. **Form data validation (P1 #4):** `form_validator_service.validate_form_data()` — validate required, type, enum, gọi từ endpoint `/documents/e-form`.
11. **Enhanced Approvals (P1 #5):** `Approval` có `step_index`, `dept_id`, `previous_status`, `new_status` — migration `0002`, FSM populate đầy đủ.
12. **Workflow FK validation (P1 #6):** `document_type_service._validate_workflow_dept_ids()` — check mọi `dept_id` trong `workflow_steps` tồn tại trong DB khi Admin lưu.
13. **EFORM submission endpoint:** `POST /documents/e-form` — validate `allow_eform`, validate `form_data`, lưu `form_data` (không phải `extracted_data`), status=`ROUTED_STEP_0`, skip AI queue.
14. **SCAN upload endpoint:** `POST /documents/upload` — validate `allow_scan`, upload S3, enqueue Redis, status=`PENDING_AI`.
15. **SLA on-the-fly:** `is_overdue` + `is_near_deadline` tính tại thời điểm query, không cần cronjob.
16. **Notification stub (P2 #7):** `notification_service.notify_status_change()` — fire-and-forget sau FSM commit, log structured, sẵn sàng thay bằng transport thực.
17. **Endpoint role guards:** Upload + E-Form → `require_student` only. Staff endpoints → `require_staff`. Admin → `require_admin`.
18. **URL naming đúng chuẩn:** `DELETE /documents/{id}/claim` (unclaim), `POST /documents/{id}/workflow-action` (FSM action).
19. **Dept binding validation (§8.5):** `user_service._validate_dept_id()` — STAFF/APPROVER bắt buộc có `dept_id`, validate FK tồn tại khi tạo/update user.
20. **Approval history trong DocumentDetail:** Batch-load actor names + dept names, trả `ApprovalHistoryItem` đầy đủ `step_index`, `dept_name`, `previous_status`, `new_status`.

### 9.2 🟡 Kiến trúc AI đã Chuẩn Bị (Mock/Decoupled)

- Cột `ai_confidence`, `ocr_raw_text`, `extracted_data` tồn tại trong DB.
- `queue_service.py` + `storage_service.py` sẵn sàng cho AI Worker (Celery/Redis).
- **Chưa kích hoạt AI Worker thực tế** — tất cả trả mock data hoặc bỏ qua.
- `notification_service.py` là stub — log only, chưa có SMTP/FCM thực.

### 9.3 🔴 Còn Thiếu (Missing Items — CẦN AI AGENT XỬ LÝ)

| # | Priority | Feature | Chi tiết |
|---|---|---|---|
| 1 | 🟡 P2 | **SLA Escalation Worker** | Chưa có background worker quét đơn quá hạn → gửi email cấp trên. Cần tích hợp Celery Beat. |
| 2 | 🟡 P2 | **Notification Transport thực** | `notification_service.py` hiện là stub (log only). Cần tích hợp SMTP (SendGrid/SMTP) hoặc FCM push. |
| 3 | 🟢 P3 | **Bulk Approval** | Chưa có endpoint `POST /documents/bulk-approve` nhận array IDs. |
| 4 | 🟢 P3 | **Duplicate Detection** | Chưa check SV nộp trùng đơn cùng loại trong 24h. |
| 5 | 🟢 P3 | **E-Form schema GET for student** | Endpoint `GET /documents/e-form/schema/{doc_type_id}` đã có nhưng chưa có role guard riêng (hiện dùng `get_current_user` — cho phép mọi role). Cân nhắc public hoặc restrict STUDENT. |
| 6 | 🟢 P3 | **Luồng FULL (nâng cao)** | Upload endpoint đã nhận `form_data` (optional) và set `submission_type=FULL`. Phần còn thiếu: bổ sung test tích hợp E2E + UX upload FULL ở màn sinh viên. |

> [!TIP]
> **Thứ tự ưu tiên tiếp theo:**
> 1. Frontend integration testing — wiring API calls với auth guard mới.
> 2. Notification transport: thêm SMTP config + SendGrid client vào `notification_service.py`.
> 3. SLA Escalation: Celery Beat task quét `sla_deadline < now` và gửi alert.
> 4. Luồng FULL: mở rộng upload endpoint nhận optional `form_data` JSON field kèm file.

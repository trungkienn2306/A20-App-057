# AI20K-013: Tài liệu Tích hợp Frontend ↔ Backend

> [!IMPORTANT]
> **DÀNH CHO AI AGENT KHI LÀM VIỆC Ở CẢ 2 PHÍA (Full-Stack).**
> Tài liệu này là "bản đồ khớp nối" chính xác giữa từng màn hình Frontend và endpoint Backend tương ứng.
> Dữ liệu được đối chiếu trực tiếp từ code thực tế: `apps/frontend/src/services/*.ts` ↔ `apps/backend/app/api/v1/*.py`.
> **AI AGENT INSTRUCTION:** Bắt buộc phải QUAN SÁT VÀ REVIEW lại code hiện tại ở các chức năng/màn hình khác trong quá trình làm việc. Nếu thấy code cũ có lỗi, vi phạm kiến trúc hoặc cần nâng cấp để đồng bộ với tính năng mới, NHẤT ĐỊNH PHẢI CHỦ ĐỘNG SỬA LẠI (Review code và sửa) thay vì chỉ chăm chăm code mỗi tính năng được giao.

---

## 1. Sơ đồ Kiến trúc Giao tiếp

```
┌─────────────────────────────────────────────────────────────┐
│                    FRONTEND (Next.js 15)                     │
│                                                             │
│  Page Component                                             │
│       │ useQuery / useMutation (@tanstack/react-query)      │
│       ▼                                                     │
│  Service Layer (services/*.ts)                              │
│       │ axios (apiClient)                                   │
│       │ Bearer Token (JWT) tự động inject qua interceptor  │
│       ▼                                                     │
│  HTTP Request → BASE_URL/api/v1/...                         │
└─────────────────────────────┬───────────────────────────────┘
                              │ HTTP/JSON
┌─────────────────────────────▼───────────────────────────────┐
│                    BACKEND (FastAPI)                         │
│                                                             │
│  Router (api/v1/*.py)                                       │
│       │                                                     │
│       ├── Auth Middleware (JWT decode, role check)          │
│       ├── CORS + Correlation-ID Middleware                  │
│       │                                                     │
│       ▼                                                     │
│  Service Layer (services/*.py)                              │
│       │ SQLAlchemy AsyncSession                             │
│       ▼                                                     │
│  Database (PostgreSQL)  +  Storage (MinIO/S3)               │
└─────────────────────────────────────────────────────────────┘
```

**Chuẩn Error response (RFC 7807-inspired):**
```json
{
  "error_code": "RESOURCE_ALREADY_CLAIMED",
  "message": "Hồ sơ đã được nhận bởi người khác",
  "status_code": 409,
  "timestamp": "2026-04-15T14:00:00Z"
}
```
Frontend **PHẢI** bắt `error_code` (không phải status_code) để handle.

---

## 2. Bảng Ánh Xạ Tổng Thể: Frontend ↔ Backend

> Cập nhật theo lần quét codebase hiện tại (Backend: `apps/backend/app/api/v1`, Frontend: `apps/frontend/src/services` + các page đang dùng service).

| Frontend Service Function | HTTP Method + Backend Endpoint | Auth | Trạng thái |
|---|---|---|---|
| `login()` | `POST /api/v1/auth/login` | ❌ Public | ✅ Hoạt động |
| `logout()` | Client-side clear token | — | ✅ Hoạt động |
| `fetchDepartments()` | `GET /api/v1/departments` | ❌ Public | ✅ Hoạt động |
| `fetchDepartmentById()` | `GET /api/v1/departments/{id}` | ❌ Public | ✅ Hoạt động |
| `createDepartment()` | `POST /api/v1/admin/departments` | 🔐 ADMIN | ✅ Hoạt động |
| `updateDepartment()` | `PUT /api/v1/admin/departments/{id}` | 🔐 ADMIN | ✅ Hoạt động |
| `deleteDepartment()` | `DELETE /api/v1/admin/departments/{id}` | 🔐 ADMIN | ✅ Hoạt động |
| `fetchDocumentTypes()` | `GET /api/v1/document-types` | ❌ Public | ✅ Hoạt động |
| `fetchDocumentTypeById()` | `GET /api/v1/document-types/{id}` | ❌ Public | ✅ Hoạt động |
| `createDocumentType()` | `POST /api/v1/admin/document-types` | 🔐 ADMIN | ✅ Hoạt động |
| `updateDocumentType()` | `PUT /api/v1/admin/document-types/{id}` | 🔐 ADMIN | ✅ Hoạt động |
| `deleteDocumentType()` | `PUT /api/v1/admin/document-types/{id}` (`is_active=false`) | 🔐 ADMIN | ✅ Hoạt động (soft-delete) |
| `updateWorkflow()` | `PUT /api/v1/admin/document-types/{id}/workflow` | 🔐 ADMIN | ✅ Hoạt động |
| `updateFormSchema()` | `PUT /api/v1/admin/document-types/{id}` | 🔐 ADMIN | ✅ Hoạt động |
| `fetchMyDocuments()` | `GET /api/v1/documents/my` | 🔐 STUDENT | ✅ Hoạt động |
| `fetchDocumentDetail()` | `GET /api/v1/documents/{id}` | 🔐 STUDENT | ✅ Hoạt động |
| `uploadDocument()` | `POST /api/v1/documents/upload` | 🔐 STUDENT | ✅ Hoạt động (SCAN + FULL với `form_data` optional) |
| `submitEForm()` | `POST /api/v1/documents/e-form` | 🔐 STUDENT | ✅ Hoạt động (đã dùng ở màn `student/e-forms/[docTypeId]`) |
| `fetchDocumentsGrouped()` | `GET /api/v1/documents/grouped` | 🔐 STAFF | ✅ Hoạt động |
| `fetchDocumentById()` | `GET /api/v1/documents/{id}` | 🔐 STAFF | ✅ Hoạt động |
| `claimDocument()` | `POST /api/v1/documents/{id}/claim` | 🔐 STAFF | ✅ Hoạt động |
| `unclaimDocument()` | `DELETE /api/v1/documents/{id}/claim` | 🔐 STAFF | ✅ Hoạt động |
| `submitWorkflowAction()` | `POST /api/v1/documents/{id}/workflow-action` | 🔐 STAFF | ✅ Hoạt động |
| `fetchReviewHistory()` | `GET /api/v1/documents/review-history` | 🔐 STAFF | ✅ Hoạt động |
| `fetchUsers()` | `GET /api/v1/admin/users` | 🔐 ADMIN | ✅ Hoạt động (đã dùng ở màn admin users/dashboard) |
| `createUser()` | `POST /api/v1/admin/users` | 🔐 ADMIN | ✅ Hoạt động |
| `updateUser()` | `PUT /api/v1/admin/users/{id}` | 🔐 ADMIN | ✅ Hoạt động |
| `deleteUser()` | `PUT /api/v1/admin/users/{id}` (set `status=INACTIVE`) | 🔐 ADMIN | ✅ Hoạt động (soft-delete) |
| `resetUserPassword()` | `POST /api/v1/admin/users/{id}/reset-password` | 🔐 ADMIN | 🔴 FE có service nhưng Backend chưa có endpoint |

---

## 3. Chi tiết từng Endpoint (Contract Spec)

### 3.1 Auth

#### `POST /api/v1/auth/login`
```typescript
// Request
{ email: string; password: string }

// Response 200
{
  access_token: string;     // JWT, lưu localStorage
  refresh_token: string;
  token_type: "bearer";
  expires_in: number;       // seconds
  user: {
    id: string;
    email: string;
    full_name: string;
    role: "STUDENT" | "STAFF" | "APPROVER" | "ADMIN";
    dept_id: string | null; // null nếu là STUDENT
  }
}

// Response 401 — Sai email/mật khẩu
{ error_code: "INVALID_CREDENTIALS", status_code: 401 }
```

---

### 3.2 Departments

#### `GET /api/v1/departments`
```typescript
// Response 200
{
  items: DepartmentRead[];  // Mảng phòng ban
  total: number;
  page: number;
  size: number;
}

// DepartmentRead shape:
{
  id: string;
  name: string;             // "Phòng Đào Tạo"
  code: string;             // "PDT"
  type: "OFFICE" | "FACULTY";
  created_at: string;       // ISO datetime
}
```

#### `POST /api/v1/admin/departments` — Tạo phòng ban
```typescript
// Request (DepartmentCreate)
{ name: string; code: string; type: "OFFICE" | "FACULTY" }

// Response 201 — DepartmentRead (như trên)
// Response 409 — Trùng name hoặc code
{ error_code: "DEPARTMENT_ALREADY_EXISTS", status_code: 409 }
```

#### `PUT /api/v1/admin/departments/{id}` — Cập nhật
```typescript
// Request (DepartmentUpdate) — tất cả optional
{ name?: string; code?: string; type?: "OFFICE" | "FACULTY" }

// Response 200 — DepartmentRead
// Response 404
{ error_code: "DEPARTMENT_NOT_FOUND", status_code: 404 }
```

#### `DELETE /api/v1/admin/departments/{id}` — Xóa
```typescript
// Response 204 No Content
// Response 409 — Phòng ban đang được dùng trong workflow
{ error_code: "DEPARTMENT_IN_USE", status_code: 409 }
```

---

### 3.3 Document Types

#### `GET /api/v1/document-types`
```typescript
// Response 200
{
  items: DocumentTypeRead[];
  total: number;
}

// DocumentTypeRead shape:
{
  id: string;
  name: string;             // "Đơn xin nghỉ vắng thi"
  description: string | null;
  sla_hours: number;        // 48
  allow_scan: boolean;
  allow_eform: boolean;
  is_active: boolean;
  workflow_steps: WorkflowStep[];  // [{dept_id: "...", role: "STAFF", on_reject: {...}}, ...]
  form_schema: FormSchema | null;  // null nếu chưa cấu hình Form Builder
  required_fields: object | null;
}

// WorkflowStep shape:
{ 
  step_index: number; 
  dept_id: string; 
  role: "STAFF" | "APPROVER";
  on_reject?: { 
    action: "RETURN_TO_STUDENT" | "ROUTE_TO_STEP" | "ROUTE_TO_DEPT" | "TERMINAL_REJECT"; 
    target_step_index?: number; 
    target_dept_id?: string; 
    reason_required?: boolean 
  }
}
```

#### `PUT /api/v1/admin/document-types/{id}/workflow` — Cập nhật N-step workflow
```typescript
// Request
{ workflow_steps: WorkflowStep[] }

// Response 200 — DocumentTypeRead
```

#### `PUT/PATCH /api/v1/admin/document-types/{id}` — Cập nhật form_schema và cấu hình *(CẦN THÊM)*
```typescript
// Request (cần backend hỗ trợ field form_schema và các flag quản lý)
{
  allow_scan?: boolean;
  allow_eform?: boolean;
  is_active?: boolean;
  description?: string;
  form_schema?: {
    fields: Array<{
      id: string;
      type: "SHORT_TEXT"|"PARAGRAPH"|"SINGLE_CHOICE"|"MULTI_CHOICE"|"DROPDOWN"|"DATE"|"SCALE"|"FILE_UPLOAD";
      label: string;
      required: boolean;
      options?: string[];   // Cho SINGLE_CHOICE, MULTI_CHOICE, DROPDOWN
      max_length?: number;  // Cho SHORT_TEXT, PARAGRAPH
      min?: number;         // Cho SCALE
      max?: number;         // Cho SCALE
      accept?: string;      // Cho FILE_UPLOAD (vd: ".pdf,.jpg")
    }>
  }
}
```

---

### 3.4 Documents — Student

#### `POST /api/v1/documents/upload` — Nộp đơn bằng Scan / Full (Luồng SCAN / FULL)
```typescript
// Request — multipart/form-data
FormData:
  file: File                // Ảnh/PDF đơn giấy
  doc_type_id: string
  form_data?: string        // JSON stringified payload (Dành cho Luồng FULL nếu hỗ trợ điền form + ảnh)
  // submission_type tự động xác định là 'SCAN' hoặc 'FULL' ở backend

// Response 202 Accepted (Async — đưa vào AI queue)
{
  document_id: string;
  status: "PENDING_AI";
  file_url: string;
  message: "Hồ sơ đã được tiếp nhận và đưa vào hàng đợi AI";
}

// Response 413 — File quá 5MB
// Response 415 — Sai định dạng file
```

#### `POST /api/v1/documents/e-form` — Nộp đơn qua E-Form động (Luồng EFORM)
```typescript
// Request — application/json
{
  doc_type_id: string;
  form_data: Record<string, unknown>;  // Payload từ Dynamic Form
  // submission_type tự động là 'EFORM' ở backend
}

// Backend sẽ validate form_data chống lại form_schema của doc_type
// Response 201 Created (Sync — không qua AI queue)
{
  document_id: string;
  status: "ROUTED_STEP_0" | "SUBMITTED"; // Thường được Auto-route vào bước 0
}

// Response 422 — form_data vi phạm form_schema
{
  error_code: "FORM_VALIDATION_ERROR",
  details: [{ field_id: "f1", message: "Trường này bắt buộc" }]
}
```

#### `GET /api/v1/documents/my` — Danh sách hồ sơ của sinh viên
```typescript
// Query params: page?, size?

// Response 200
{
  items: StudentDocumentListItem[];
  total: number;
  page: number;
  size: number;
}

// StudentDocumentListItem:
{
  id: string;
  doc_type_id: string;
  document_type_name: string;
  status: DocumentStatus;
  created_at: string;
  updated_at: string;
  file_name: string;
}
```

#### `GET /api/v1/documents/{id}` — Chi tiết hồ sơ (cả Student lẫn Staff)
```typescript
// Response 200 — IDOR protected (Student chỉ xem của mình)
{
  id: string;
  doc_type_id: string;
  document_type_name: string;
  status: DocumentStatus;
  file_url: string | null;          // S3 URL (Luồng SCAN / FULL)
  form_data: Record<string, any> | null; // (Luồng EFORM / FULL)
  submission_type: "SCAN" | "EFORM" | "FULL";
  workflow_progress: {
    current_step: number;
    total_steps: number;
    current_dept_name: string;
  };
  ai_analysis: {                    // Mock data hiện tại
    confidence: number | null;      // 0.0–1.0
    extracted_data: object | null;
  } | null;
  routing_history: Array<{
    dept_name: string;
    action: string;
    timestamp: string;
  }>;
}

// Response 403 — Student xem đơn của người khác
{ error_code: "FORBIDDEN", status_code: 403 }
// Response 404
{ error_code: "DOCUMENT_NOT_FOUND", status_code: 404 }
```

---

### 3.5 Documents — Staff / Approver

#### `GET /api/v1/documents/grouped` — Swimlane Dashboard
```typescript
// Chỉ trả đơn có current_dept_id == staff.dept_id

// Response 200
Array<{
  doc_type_id: string;
  doc_type_name: string;
  total: number;
  documents: Array<{
    id: string;
    status: DocumentStatus;
    current_step_index: number;
    sla_deadline: string;
    is_overdue: boolean;        // Backend tính sẵn
    is_near_deadline: boolean;  // < 4h còn lại
    ai_confidence: number | null;
    locked_by: { id: string; display_name: string } | null;
    doc_type_name: string;
  }>;
}>
```

#### `POST /api/v1/documents/{id}/claim` — Nhận xử lý (Pessimistic lock)
```typescript
// Response 200
{ document_id: string; locked_by_id: string; locked_at: string }

// Response 409 — Đã bị người khác claim
{ error_code: "RESOURCE_ALREADY_CLAIMED", status_code: 409 }
```

#### `DELETE /api/v1/documents/{id}/claim` — Trả lại (Unclaim)
```typescript
// Response 204 No Content
// Response 403 — Không phải người đang giữ
{ error_code: "FORBIDDEN", status_code: 403 }
```

#### `POST /api/v1/documents/{id}/workflow-action` — Hành động FSM
```typescript
// Request (WorkflowActionRequest)
{
  action: "APPROVED" | "REJECTED" | "REQUEST_REVISION" | "TRANSFERRED";
  comment?: string;    // BẮT BUỘC nếu action = REJECTED hoặc REQUEST_REVISION
  target_dept_id?: string;  // BẮT BUỘC nếu action = TRANSFERRED
}
// Chú thích: Khi action = REJECTED, status kết quả sẽ phụ thuộc vào config `on_reject` của bước hiện tại.

// Response 200 — DocumentDetail (trạng thái mới sau FSM)

// Response 400 — Thiếu comment khi REJECT
{ error_code: "COMMENT_REQUIRED", status_code: 400 }
// Response 403 — Staff không thuộc phòng đang giữ đơn
{ error_code: "FORBIDDEN", status_code: 403 }
// Response 409 — Đơn chưa được claim (locked_by_id = null)
{ error_code: "DOCUMENT_NOT_CLAIMED", status_code: 409 }
```

---

### 3.6 Admin — Users *(Backend + FE đã tích hợp)*

> [!NOTE]
> Nâng cấp tiếp theo đã được chốt nghiệp vụ:
> - `STUDENT` phải luôn có `dept_id = null`.
> - `STAFF/APPROVER` bắt buộc có `dept_id`.
> - Khi admin đổi phòng ban user, hiệu lực phân quyền theo phòng ban áp dụng từ lần login/refresh token tiếp theo.
> - Xem spec triển khai tại `docs/10-ai-agent-context/08-admin-dynamic-user-dept-workflow-config.md`.

#### `GET /api/v1/admin/users`
```typescript
// Query: role?, dept_id?, page?, size?
// Response 200 — PaginatedResponse<UserRead>
{
  items: Array<{
    id: string;
    full_name: string;
    email: string;
    mssv_staff_id: string;
    role: "STUDENT" | "STAFF" | "APPROVER" | "ADMIN";
    dept_id: string | null;
    dept_name: string | null;    // JOIN từ departments
    is_active: boolean;
    created_at: string;
  }>;
  total: number;
}
```

#### `POST /api/v1/admin/users`
```typescript
// Request
{
  full_name: string;
  email: string;
  mssv_staff_id: string;
  role: "STUDENT" | "STAFF" | "APPROVER" | "ADMIN";
  dept_id?: string;   // required nếu role = STAFF hoặc APPROVER
  password: string;
}
// Response 201 — UserRead
// Response 409 — Email hoặc MSSV đã tồn tại
```

#### `PUT /api/v1/admin/users/{id}`
```typescript
// Request — tất cả optional
{ full_name?, email?, role?, dept_id?, is_active?, password? }
// Response 200 — UserRead
```

---

## 4. Trạng thái Đứt Gãy (Broken Integrations)

Dưới đây là các điểm đứt gãy theo code thực tế hiện tại:

| # | Vấn đề | Mức độ | Bên bị lệch | Action đề xuất |
|---|---|---|---|---|
| 1 | FE có `resetUserPassword()` gọi `POST /api/v1/admin/users/{id}/reset-password`, backend chưa có endpoint | Trung bình | FE ↔ Backend feature gap | Hoặc triển khai endpoint backend, hoặc gỡ/ẩn tính năng FE tránh dead API |
| 2 | `fetchDocumentById()` dùng chung endpoint với student (`GET /documents/{id}`), phân quyền xử lý ở backend theo role | Thấp | Khác mô tả cũ | Giữ nguyên endpoint, bổ sung ghi chú role-based behavior trong docs |

---

## 5. Token & Auth Flow

```
1. POST /api/v1/auth/login → {access_token, refresh_token, user}
2. Frontend lưu: localStorage['access_token'], localStorage['user_context']
3. apiClient (axios) interceptor tự inject: Authorization: Bearer <token>
4. Khi 401: refresh tự động **chưa thấy rõ** ở `apiClient` (cần kiểm tra/hoàn thiện interceptor refresh)
5. Logout: clearTokens() → redirect /login
```

**Token Payload (JWT Decoded):**
```json
{
  "sub": "user-uuid",
  "role": "STAFF",
  "dept_id": "dept-uuid",
  "exp": 1744830000
}
```

---

## 6. Quy ước Dữ liệu

| Rule | Chi tiết |
|---|---|
| **Date/Time** | Luôn UTC ISO 8601: `"2026-04-15T14:00:00Z"`. Dùng `date-fns` để format hiển thị tiếng Việt. |
| **ID** | UUID string (v4). Không dùng số nguyên tự tăng cho entity chính. |
| **Pagination** | `{ items: T[], total: int, page: int, size: int }` — chuẩn thống nhất. |
| **Error** | `{ error_code: string, message: string, status_code: int }` — FE bắt `error_code`. |
| **JSONB fields** | `form_schema`, `form_data`, `extracted_data`, `workflow_steps` — trả về object hoặc `null`. |
| **AI fields** | `ai_confidence` là float 0.0–1.0. Mock data hiện tại. Không hiển thị % trong logic thật. |

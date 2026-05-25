# AI20K-013: Đặc tả Màn hình Frontend — Screen-by-Screen Spec

> [!IMPORTANT]
> **GROUND TRUTH cho từng màn hình.** Tài liệu này mô tả chính xác từng màn **đã thực thi** và **cần xây thêm**. Mỗi màn bao gồm: Route, Role, API liên quan, CRUD logic và thiết kế UI.
> **AI AGENT INSTRUCTION:** Bắt buộc phải QUAN SÁT VÀ REVIEW lại code hiện tại ở các chức năng/màn hình khác trong quá trình làm việc. Nếu thấy code cũ có lỗi, vi phạm kiến trúc hoặc cần nâng cấp để đồng bộ với tính năng mới, NHẤT ĐỊNH PHẢI CHỦ ĐỘNG SỬA LẠI (Review code và sửa) thay vì chỉ chăm chăm code mỗi tính năng được giao.

---

## MỤC LỤC

| ID | Tên màn hình | Route | Role | Trạng thái |
|---|---|---|---|---|
| SCR-AUTH-01 | Đăng nhập | `/login` | All | ✅ Hoàn thiện |
| SCR-ADM-01 | Quản lý Phòng Ban | `/admin/departments` | Admin | ✅ Hoàn thiện |
| SCR-ADM-02 | Quản lý Loại Hồ sơ | `/admin/document-types` | Admin | ✅ Hoàn thiện |
| SCR-ADM-03 | Quản lý Người dùng | `/admin/users` | Admin | ✅ Hoàn thiện |
| SCR-ADM-04 | Visual Form Builder | `/admin/document-types/[id]/form-builder` | Admin | ✅ Hoàn thiện |
| SCR-STF-01 | Hàng đợi Hồ sơ | `/staff/dashboard` | Staff, Approver | ✅ Hoàn thiện |
| SCR-STF-02 | Chi tiết & Xét duyệt | `/staff/documents/[id]` | Staff, Approver | ✅ Hoàn thiện |
| SCR-STU-01 | Hồ sơ của tôi | `/student/documents` | Student | ✅ Hoàn thiện |
| SCR-STU-02 | Chi tiết Hồ sơ | `/student/documents/[id]` | Student | ✅ Hoàn thiện |
| SCR-STU-03 | Nộp đơn (Scan/Upload) | `/student/upload` | Student | ✅ Hoàn thiện |
| SCR-STU-04 | Nộp đơn (E-Form động) | `/student/e-forms/[docTypeId]` | Student | ✅ Hoàn thiện |

---

## SCR-AUTH-01 — Đăng nhập

- **Route:** `/login`
- **Role:** Tất cả
- **File:** `app/login/page.tsx`, `components/auth/LoginForm.tsx`
- **Trạng thái:** ✅ Hoàn thiện

### Luồng xử lý
1. User nhập Email + Password → submit.
2. `POST /api/v1/auth/login` → nhận `access_token` (JWT).
3. Lưu token vào `localStorage` hoặc cookie.
4. Redirect theo `role`: Admin → `/admin/dashboard`, Staff → `/staff/dashboard`, Student → `/student/documents`.

### UI Layout
```
┌──────────────────────────────────────┐
│     Logo Trường + Tên Hệ thống       │
│                                      │
│   Email Input                        │
│   Password Input (show/hide toggle)  │
│                                      │
│   [ Đăng nhập ] Button (primary)     │
│                                      │
│   "Quên mật khẩu?" link             │
└──────────────────────────────────────┘
```

---

## SCR-ADM-01 — Quản lý Phòng Ban

- **Route:** `/admin/departments`
- **Role:** Admin
- **File:** `app/admin/departments/page.tsx`, `app/admin/departments/DepartmentFormModal.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **PRD:** F11

### CRUD Mapping
| Action | API Endpoint | Method |
|---|---|---|
| Đọc danh sách | `GET /api/v1/departments` | useQuery |
| Tạo mới | `POST /api/v1/admin/departments` | useMutation |
| Cập nhật | `PUT /api/v1/admin/departments/{id}` | useMutation |
| Xóa | `DELETE /api/v1/admin/departments/{id}` | useMutation + ConfirmDialog |

### Form Fields (DepartmentFormModal)
| Field | Validation |
|---|---|
| `name` | required, min 2 chars |
| `code` | required, max 20 chars, uppercase |
| `type` | required, enum `OFFICE` hoặc `FACULTY` |

### UI Layout
```
┌─ Page Header: "Quản lý Phòng ban" + [+ Thêm phòng ban] button ──┐
│                                                               │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐  ← Stat cards (3)  │
│  │ Tổng: 12 │ │ Phòng: 5 │ │ Khoa: 7  │                    │
│  └──────────┘ └──────────┘ └──────────┘                    │
│                                                               │
│  [Tất cả] [Phòng ban] [Khoa]  ← Filter chips               │
│                                                               │
│  ┌── Table ──────────────────────────────────────────┐      │
│  │ Tên | Mã code | Loại Badge | Ngày tạo | Actions  │      │
│  │ Phòng Đào Tạo | PDT | [Phòng] | 01/01 | ✏️ 🗑️  │      │
│  └─────────────────────────────────────────────────┘       │
│  [Pagination Bar]                                            │
└─────────────────────────────────────────────────────────────┘
```

---

## SCR-ADM-02 — Quản lý Loại Hồ sơ

- **Route:** `/admin/document-types`
- **Role:** Admin
- **File:** `app/admin/document-types/page.tsx`, `DocumentTypeFormModal.tsx`, `WorkflowBuilderModal.tsx`, `OnRejectPanel.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **PRD:** F13, F14

### CRUD Mapping
| Action | API Endpoint | Method |
|---|---|---|
| Đọc danh sách | `GET /api/v1/document-types` | useQuery |
| Tạo mới | `POST /api/v1/admin/document-types` | useMutation |
| Cập nhật | `PUT /api/v1/admin/document-types/{id}` | useMutation |
| Cấu hình Workflow | `PUT /api/v1/admin/document-types/{id}/workflow` | useMutation |
| Cấu hình Form Schema | `PUT /api/v1/admin/document-types/{id}` (update `form_schema`) | useMutation |

### Form Fields (DocumentTypeFormModal)
| Field | Validation |
|---|---|
| `name` | required, min 3 chars |
| `sla_hours` | required, number, min 1 |

### WorkflowBuilderModal (🟡 ĐÃ CÓ cơ bản — Cần cập nhật thêm on_reject config)

> **UI Design Reference:** `docs/fe_references/scr-adm-02-workflow-builder/screen.html`
> Mở file HTML này để xem toàn bộ giao diện N-step Builder (thêm/xóa/kéo thả bước, cấu hình on_reject cho từng bước theo chuẩn Digital Chancellor).

Cho phép Admin kéo thả các bước phê duyệt theo luồng N-bước tùy ý.
**Mỗi bước (Step Row) cần có thêm panel cấu hình Rejection Routing:**

```
┌── Step 1: Phòng Đào Tạo — STAFF ────────────────────────────────┐
│  [↕ Drag]  Phòng ĐT [Dropdown]   Role: STAFF [Select]           │
│                                                                   │
│  ── Khi bị từ chối (on_reject): ─────────────────────────────── │
│  Hành động: [ Trả về sinh viên ▼ ]                              │
│             Options: Trả về SV | Về bước N | Về phòng ban khác | Hủy hoàn toàn │
│  Bắt buộc lý do: [✓ Có]                                        │
└─────────────────────────────────────────────────────────────────┘
```

| `on_reject.action` cần render | Component |
|---|---|
| `RETURN_TO_STUDENT` | Chỉ cần checkbox "Bắt buộc lý do" |
| `ROUTE_TO_STEP` | Thêm Select chọn bước đích (chỉ hiện bước trước bước hiện tại) |
| `ROUTE_TO_DEPT` | Thêm Select chọn phòng ban (gọi API GET departments) |
| `TERMINAL_REJECT` | Chỉ checkbox — cảnh báo đỏ "Hủy vĩnh viễn" |

> [!IMPORTANT]
> **Logic điều kiện `ROUTE_TO_STEP`:** Dropdown bước đích chỉ được hiển thị các bước có `step_index < step_index hiện tại`. Validate phía client trước khi gọi API.

### Form Builder UI (THIẾU — Cần xây)
Cần tạo thêm màn `SCR-ADM-04` (Form Builder) hoặc tích hợp thêm tab "Cấu hình Form" bên cạnh tab "Quy trình" trong màn này.

---

## SCR-ADM-03 — Quản lý Người dùng

- **Route:** `/admin/users`
- **File:** `app/admin/users/page.tsx`, `UserFormModal.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **Role:** Admin
- **PRD:** US-AD02
- **UI Design Reference:** `docs/fe_references/scr-adm-03-users/screen.html` (Mở file HTML này để xem bản thiết kế tĩnh The Digital Chancellor làm base code React).
- **Backend API:** ĐÃ CÓ tại `v1/admin/users.py` — chỉ cần làm Frontend

### CRUD cần xây
| Action | API Endpoint |
|---|---|
| Danh sách users | `GET /api/v1/admin/users?role=&dept_id=` |
| Tạo user | `POST /api/v1/admin/users` |
| Cập nhật user | `PUT /api/v1/admin/users/{id}` |
| Đổi role | `PUT /api/v1/admin/users/{id}` (only role field) |
| Vô hiệu hóa | `PUT /api/v1/admin/users/{id}` (status = INACTIVE) |

### Form Fields (Cần tạo UserFormModal)
| Field | Validation |
|---|---|
| `full_name` | required |
| `email` | required, email format |
| `mssv_staff_id` | required |
| `role` | required, enum: `STUDENT`, `STAFF`, `APPROVER`, `ADMIN` |
| `dept_id` | **required và phải chọn khi role = STAFF hoặc APPROVER** (hidden + disabled khi role = STUDENT/ADMIN) |
| `password` | required khi Create, optional khi Edit |

> [!IMPORTANT]
> **Department Binding Rule — BẮT BUỘC trên UI:**
> - Khi Admin chọn `role = STAFF` hoặc `APPROVER`: Field `dept_id` phải **hiện ra** và trở thành **bắt buộc**.
> - Khi Admin chọn `role = STUDENT` hoặc `ADMIN`: Field `dept_id` phải **ẩn đi**.
> - Frontend validate bằng Zod: `dept_id: z.string().uuid().optional().superRefine((val, ctx) => { if (needsDept && !val) ctx.addIssue(...) })`
> - Nếu Admin bỏ trống `dept_id` cho STAFF/APPROVER → hiện lỗi đỏ "Nhân viên/Approver bắt buộc phải được gán phòng ban".

### UI Layout đề xuất
```
┌─ Page Header: "Quản lý Người dùng" + [+ Thêm] ────────────┐
│                                                              │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐              │
│  │Total   │ │Student │ │  Staff │ │ Admin  │  ← Stat cards │
│  └────────┘ └────────┘ └────────┘ └────────┘              │
│                                                              │
│  Search Input | Filter by Role | Filter by Dept             │
│                                                              │
│  ┌── Table ─────────────────────────────────────────┐      │
│  │ Họ tên | MSSV | Email | Role Badge | Phòng | ✏️  │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

---

## SCR-ADM-04 — Visual Form Builder

- **Route:** `/admin/document-types/[id]/form-builder`
- **File:** `app/admin/document-types/[id]/form-builder/page.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **Role:** Admin
- **PRD:** F14
- **UI Design Reference:** `docs/fe_references/scr-adm-04-form-builder/screen.html` (Mở file HTML này làm base mẫu UI kéo thả và chia layout theo chuẩn thẩm mỹ).
- **Đây là tính năng ưu tiên P1 cần xây**

### Luồng xử lý
1. Admin nhấn "Cấu hình Form" từ SCR-ADM-02.
2. Load `GET /api/v1/admin/document-types/{id}` → lấy `form_schema` hiện tại.
3. Hiển thị Editor: danh sách fields, mỗi field có: Type, Label, Required toggle, Options (cho Multi-choice).
4. Admin thêm/xóa/sắp xếp fields.
5. Bấm Save → `PUT /api/v1/admin/document-types/{id}` với body `{ form_schema: {...} }`.

### Field types cần hỗ trợ
| Type (DB value) | Tên hiển thị | Extra config |
|---|---|---|
| `SHORT_TEXT` | Câu trả lời ngắn | max_length |
| `PARAGRAPH` | Đoạn văn | max_length |
| `SINGLE_CHOICE` | Chọn một | options[] |
| `MULTI_CHOICE` | Chọn nhiều | options[] |
| `DROPDOWN` | Dropdown | options[] |
| `DATE` | Ngày / Giờ | — |
| `SCALE` | Thang điểm | min, max, labels |
| `FILE_UPLOAD` | Tải tệp lên | accept (mime types) |
| `GRID_RADIO` | Lưới chọn một | rows[], columns[] |
| `GRID_CHECKBOX` | Lưới chọn nhiều | rows[], columns[] |

### UI Layout đề xuất
```
┌─ "Cấu hình Form: Đơn xin nghỉ việc" ─────────────────────┐
│                                                              │
│  [← Quay lại]          [Xem trước] [Lưu Form]             │
│                                                              │
│  ┌── Danh sách Fields ──┐  ┌── Editor Chi tiết ──────────┐ │
│  │ 📝 Họ và tên       │  │ Field Type: [Short Text ▼]  │ │
│  │ 📋 Lý do           │  │ Label: [Họ và tên         ] │ │
│  │ 🔘 Hình thức        │  │ Required: [✓]               │ │
│  │ 📎 Minh chứng       │  │ Max Length: [150           ] │ │
│  │ [+ Thêm field]     │  │                              │ │
│  └─────────────────────┘  └──────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

---

## SCR-STF-01 — Hàng đợi Hồ sơ (Staff Dashboard)

- **Route:** `/staff/dashboard`
- **Role:** Staff, Approver
- **File:** `app/staff/dashboard/page.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **PRD:** F08

### API
| Action | Endpoint |
|---|---|
| Lấy hồ sơ nhóm theo loại | `GET /api/v1/documents/grouped` |
| Nhận xử lý (Claim) | `POST /api/v1/documents/{id}/claim` |
| Trả lại (Unclaim) | `DELETE /api/v1/documents/{id}/claim` |
| Polling mới nhất | Auto refetch mỗi **30 giây** |

### Logic đặc biệt
- **Department-Scoped Filter (CORE):** API `GET /api/v1/documents/grouped` đã tự lọc theo `dept_id` của user theo JWT. Frontend **KHÔNG cần** và **KHÔNG được** thêm filter `dept_id` thủ công — backend chịu trách nhiệm hoàn toàn. Nếu response trả về hồ sơ của phòng khác → đây là bug backend.
- **Swimlane:** Nhóm theo `doc_type_name`, accordion toggle.
- **SLA flags:** `is_overdue` → chip đỏ, `is_near_deadline` (< 4h) → chip vàng.
- **Claim lock:** Nếu `locked_by.id !== currentUserId` → disable nút Nhận, hiển thị tên người đang giữ.
- **409 Conflict:** Khi Claim bị race condition → Toast lỗi "Hồ sơ đã được nhận bởi người khác".
- **AI confidence bar:** Thanh progress 3px cuối mỗi row (hiển thị confidence từ 0→100%).
- **NEEDS_UPDATE badge:** Hồ sơ ở trạng thái `NEEDS_UPDATE` hiển thị badge vàng "Chờ SV bổ sung" — không cho Claim được cho đến khi SV resubmit.

### UI Layout
```
┌─ "Hàng đợi Hồ sơ" (N hồ sơ đang chờ) ────────────────────┐
│                                                               │
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐             │
│  │ 24 hs  │ │ 3 quá  │ │ 2 của  │ │ 30s    │ ← Stat cards │
│  │ đang   │ │  hạn   │ │  tôi   │ │update  │              │
│  └────────┘ └────────┘ └────────┘ └────────┘             │
│                                                               │
│  ⚠️ Banner đỏ: "3 hồ sơ quá hạn SLA — xử lý ngay"         │
│                                                               │
│  [Tất cả] [Đơn Nghỉ Vắng] [Đơn Bảo Lưu]  ← Filter chips  │
│                                                               │
│  ▼ Đơn Xin Nghỉ Vắng (8) [2 quá hạn]                      │
│  │ 🔴 Quá hạn | PROCESSING | Bước 2 | #A1B2C3 | [Nhận]    │
│  │ 🟡 còn 2h  | PENDING_AI | Bước 1 | #D4E5F6 | [Nhận]    │
│                                                               │
│  ▶ Đơn Bảo Lưu (3)                                          │
└─────────────────────────────────────────────────────────────┘
```

---

## SCR-STF-02 — Chi tiết & Xét duyệt Hồ sơ

- **Route:** `/staff/documents/[id]`
- **Role:** Staff (phải đã Claim), Approver
- **File:** `app/staff/documents/[id]/page.tsx`, `RejectDialog.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **PRD:** F09

### API
| Action | Endpoint |
|---|---|
| Chi tiết hồ sơ | `GET /api/v1/documents/{id}` |
| Duyệt / từ chối / yêu cầu bổ sung | `POST /api/v1/documents/{id}/workflow-action` |
| Xem ảnh đơn gốc | `GET` file_url từ S3 (ảnh hiển thị trong iframe/img) |

### RejectDialog — Dynamic Rejection Routing Preview (Xong)

Khi Staff/Approver bấm **"Từ chối"**, hiển thị dialog phải cho thấy trước kết quả routing (đọc từ `doc_type.workflow_steps[current_step].on_reject`):

```
┌─ Xác nhận Từ chối Hồ sơ #A1B2C3 ──────────────────────────┐
│                                                               │
│  ⚠️ Hành động sau khi từ chối (theo cấu hình Admin):        │
│                                                               │
│  [ROUTE_TO_STEP] → Hồ sơ sẽ quay về: Phòng Đào Tạo (Bước 0)│
│  hoặc                                                         │
│  [RETURN_TO_STUDENT] → Hồ sơ sẽ trả về Sinh viên bổ sung    │
│  hoặc                                                         │
│  [TERMINAL_REJECT] → 🔴 Hồ sơ sẽ bị HỦY VĨNH VIỄN         │
│                                                               │
│  Lý do từ chối *                                             │
│  [                                          ] (required)     │
│                                                               │
│  [Hủy bỏ]                    [Xác nhận Từ chối]             │
└─────────────────────────────────────────────────────────────┘
```

| Logic FE để hiển thị | Nguồn dữ liệu |
|---|---|
| `on_reject.action` text | `doc.doc_type.workflow_steps[doc.current_step_index].on_reject.action` |
| Tên phòng ban đích | `doc.doc_type.workflow_steps[on_reject.target_step_index].dept_name` |
| `reason_required` | Nếu `true` → disable nút "Xác nhận" khi textarea trống |

### UI Layout 2 cột
```
┌─ Chi tiết Hồ sơ #A1B2C3 ──────────────────────────────────┐
│                                                               │
│  ┌── File Đơn gốc (60%) ─────┐  ┌── Thông tin (40%) ──────┐ │
│  │                            │  │ Loại: Đơn Nghỉ Vắng      │ │
│  │  [Ảnh scan / PDF viewer]  │  │ Sinh viên: Nguyễn Văn A  │ │
│  │                            │  │ MSSV: 20210001           │ │
│  │                            │  │ Ngày nộp: 15/04/2026     │ │
│  │                            │  │ SLA: ⚠️ còn 2 giờ        │ │
│  │                            │  │                          │ │
│  │                            │  │ AI Extracted:            │ │
│  │                            │  │ • Tên: Nguyễn Văn A      │ │
│  │                            │  │ • MSSV: 20210001         │ │
│  │                            │  │ Confidence: ████░ 78%    │ │
│  └────────────────────────────┘  │                          │ │
│                                   │ [✅ Duyệt] [❌ Từ chối] │ │
│                                   │ [📋 Yêu cầu bổ sung]   │ │
│                                   └──────────────────────────┘ │
│                                                               │
│  ── Lịch sử xử lý ────────────────────────────────────────  │
│  • 15/04 14:00 — Nhân viên A đã nhận xử lý                  │
│  • 15/04 09:00 — Hệ thống định tuyến đến Phòng ĐT           │
└─────────────────────────────────────────────────────────────┘
```

---

## SCR-STU-01 — Hồ sơ của tôi

- **Route:** `/student/documents`
- **Role:** Student
- **File:** `app/student/documents/page.tsx`, `components/student/DocumentList.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **PRD:** F07, US-S03

### API
| Action | Endpoint |
|---|---|
| Danh sách hồ sơ của SV | `GET /api/v1/documents/my` |

### UI Layout
```
┌─ "Hồ sơ của tôi" + [Nộp đơn mới] ←────────────────────────┐
│                                                               │
│  ┌── DocumentStatusCard ─────────────────────────────────┐  │
│  │ [📄] Đơn Xin Nghỉ Vắng       [PROCESSING] [Bước 2/3] │  │
│  │ Nộp ngày: 15/04/2026         SLA: còn 4 giờ           │  │
│  │ [Xem chi tiết →]                                       │  │
│  └────────────────────────────────────────────────────────┘  │
│  ┌── DocumentStatusCard ─────────────────────────────────┐  │
│  │ [📄] Đơn Bảo Lưu             [APPROVED] ✅            │  │
│  └────────────────────────────────────────────────────────┘  │
│  (Loading: hiện Skeleton cards)                               │
└─────────────────────────────────────────────────────────────┘
```

> [!NOTE]
> **Cần nâng cấp:** Màn này đang dùng `useEffect` + `useState` thay vì `useQuery`. Nên refactor sang `useQuery` để nhất quán pattern (xem SCR-ADM-01).

---

## SCR-STU-02 — Chi tiết Hồ sơ (Student View)

- **Route:** `/student/documents/[id]`
- **Role:** Student (chỉ xem hồ sơ của chính mình)
- **File:** `app/student/documents/[id]/page.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **PRD:** F07, US-S03

### API
| Action | Endpoint |
|---|---|
| Chi tiết hồ sơ (bao gồm history) | `GET /api/v1/documents/{id}` |

### NEEDS_UPDATE Resubmit Flow (Xong)

Khi hồ sơ có status `NEEDS_UPDATE` (bị từ chối và trả về SV để bổ sung):
- Hiển thị **banner cảnh báo vàng** với lý do từ chối (lấy từ `approvals` audit row gần nhất có `action = REJECTED`).
- Hiển thị **nút "Bổ sung & Nộp lại"** — link đến `/student/e-forms/[docTypeId]?resubmit={docId}` (với EFORM) hoặc upload lại (với SCAN).
- Nút bổ sung chỉ hiện khi `status === 'NEEDS_UPDATE'`.

### UI Layout
```
┌─ Chi tiết Hồ sơ — Đơn Xin Nghỉ Vắng ─────────────────────┐
│                                                               │
│  ── Timeline Stepper ─────────────────────────────────────  │
│  ● Đã tiếp nhận → ● Đang xử lý → ○ Chờ phê duyệt → ○ KQ  │
│                                                               │
│  [Trạng thái NEEDS_UPDATE → Hiện banner vàng]               │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ ⚠️ Hồ sơ yêu cầu bổ sung thông tin                │   │
│  │ Lý do: "Thiếu giấy nhập viện có mộc xác nhận"      │   │
│  │ Từ: Khoa CNTT — 15/04/2026 14:30                    │   │
│  │              [📎 Bổ sung & Nộp lại →]              │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                               │
│  ── Thông tin đơn ─────────────────────────────────────────  │
│  Loại: Đơn xin nghỉ vắng thi                                │
│  Ngày nộp: 15/04/2026 | SLA: 48 giờ                        │
│  Trạng thái: [NEEDS_UPDATE]                                  │
│                                                               │
│  ── Lịch sử xử lý ─────────────────────────────────────────  │
│  • Bước 1 — Khoa CNTT TỪ CHỐI: "Thiếu giấy nhập viện"      │
│  • Bước 0 — Phòng Đào Tạo đã tiếp nhận                     │
│  • AI xác nhận độ tin cậy 89%                               │
└─────────────────────────────────────────────────────────────┘
```

---

## SCR-STU-03 — Nộp đơn bằng Scan/Upload (Luồng SCAN)

- **Route:** `/student/upload`
- **Role:** Student
- **File:** `app/student/upload/page.tsx`, `components/student/DocumentUploadForm.tsx`
- **Trạng thái:** ✅ Hoàn thiện (`submission_type = 'SCAN'`)
- **PRD:** F01, F02, US-S01

### API
| Action | Endpoint |
|---|---|
| Upload file (SCAN/FULL) | `POST /api/v1/documents/upload` (multipart/form-data) |
| Lấy danh sách loại đơn | `GET /api/v1/document-types` (để chọn loại mặc định) |

### Form Fields
| Field | Validation |
|---|---|
| `doc_type_id` | required — chọn loại đơn |
| `file` | required — JPG/PNG/PDF, max 5MB |
| `submission_type` | fixed: `'SCAN'` |

### UI Layout
```
┌─ "Nộp Hồ sơ Mới" ────────────────────────────────────────┐
│                                                               │
│  Chọn loại đơn: [Dropdown danh sách DocumentTypes]         │
│                                                               │
│  Upload file:                                                 │
│  ┌─────────────────────────────────────────────────────┐   │
│  │          📤 Kéo thả file hoặc click để chọn         │   │
│  │          (JPG, PNG, PDF — tối đa 5MB)               │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                               │
│  [File preview nếu là ảnh]                                   │
│                                                               │
│  [Nộp đơn] Button (disabled khi chưa chọn file)            │
└─────────────────────────────────────────────────────────────┘
```

---

## SCR-STU-04 — Nộp đơn bằng E-Form Động (Luồng EFORM)

- **Route:** `/student/e-forms/[docTypeId]`
- **Role:** Student
- **File:** `app/student/e-forms/[docTypeId]/page.tsx`, `components/forms/DynamicEForm.tsx`
- **Trạng thái:** ✅ Hoàn thiện
- **PRD:** F06, F14, US-S07

### API
| Action | Endpoint |
|---|---|
| Lấy form schema | `GET /api/v1/document-types/{id}` → field `form_schema` |
| Nộp form data | `POST /api/v1/documents/e-form` (JSON body) |

### Luồng xử lý cần implement
1. Load `?docTypeId` từ URL param.
2. `GET /api/v1/document-types/{docTypeId}` → lấy `form_schema`.
3. `buildZodSchema(form_schema.fields)` → tạo Zod schema động.
4. `useForm({ resolver: zodResolver(dynamicSchema) })` → khởi tạo form.
5. `map` qua `form_schema.fields` → render `<FieldRenderer>` cho từng field (SHORT_TEXT, DROPDOWN, v.v.).
6. Submit → `POST /api/v1/documents/e-form` với `{ doc_type_id, form_data: {...} }`.
7. Redirect về `/student/documents` sau khi thành công.

### UI Layout
```
┌─ "Nộp đơn: Đơn xin nghỉ vắng thi" ───────────────────────┐
│                                                               │
│  ── Các trường nhập liệu (sinh từ form_schema) ───────────  │
│                                                               │
│  Họ và tên *                                                 │
│  [________________________]                                  │
│                                                               │
│  Lý do xin nghỉ *                                           │
│  [                        ]                                  │
│  [    Textarea             ]                                  │
│                                                               │
│  Hình thức * (Single choice)                                 │
│  ○ Trực tiếp   ○ Trực tuyến                                 │
│                                                               │
│  Minh chứng (File upload)                                    │
│  [📎 Chọn file]                                             │
│                                                               │
│  Validation errors hiển thị dưới mỗi field (màu đỏ)        │
│                                                               │
│  [Nộp đơn] Button                                            │
└─────────────────────────────────────────────────────────────┘
```

> [!IMPORTANT]
> Khi nộp qua EFORM, KHÔNG cần upload ảnh vật lý (`file_url` = null). Backend validate `form_data` chống lại `form_schema`. Nếu validation fail → `422 Unprocessable Entity`.

# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU: Database Schema (Từ Tổng Quan Đến Chi Tiết)

**Người lập:** AI Software Design Engineer
**RDBMS:** PostgreSQL 15 (qua SQLModel / SQLAlchemy 2.0 Async)

---

## 1. Kiến trúc CSDL Tổng Quan (High-level ERD)

Dữ liệu của hệ thống được chia thành 4 phân hệ (Domains) chính:
1. **Quản lý Định danh & Quyền truy cập (IAM):** `users`.
2. **Cấu trúc Tổ chức (Organization):** `departments`.
3. **Quy trình Hồ sơ (Document Workflow):** `document_types` (cấu hình), `documents` (thực thể), `approvals` (audit trail).
4. **Thông báo người dùng (Notifications):** `notifications`.

```mermaid
erDiagram
    USERS ||--o{ DOCUMENTS : "nộp (sinh viên)"
    USERS }|--|| DEPARTMENTS : "thuộc về (nhân sự)"
    DEPARTMENTS ||--o{ DOCUMENTS : "tiếp nhận & xử lý"
    DOCUMENT_TYPES ||--o{ DOCUMENTS : "định nghĩa loại đơn"
    DOCUMENTS ||--o{ APPROVALS : "có lịch sử duyệt"
    USERS ||--o{ APPROVALS : "thực hiện duyệt"
    USERS ||--o{ NOTIFICATIONS : "nhận thông báo"
    DOCUMENTS ||--o{ NOTIFICATIONS : "phát sinh thông báo"

    USERS {
        uuid id PK
        string role "STUDENT | STAFF | APPROVER | ADMIN"
        string email
        uuid dept_id FK "null nếu STUDENT"
    }
    DEPARTMENTS {
        uuid id PK
        string name
        string code
        string type "OFFICE | FACULTY"
    }
    DOCUMENT_TYPES {
        uuid id PK
        string name "Tên loại đơn"
        int sla_hours "SLA giải quyết"
        jsonb workflow_steps "Cấu hình luồng N-bước"
        jsonb form_schema "Cấu hình Dynamic Form"
        jsonb required_fields "Cấu hình AI extraction"
    }
    DOCUMENTS {
        uuid id PK
        uuid student_id FK
        uuid doc_type_id FK
        string submission_type "SCAN | EFORM | FULL"
        int current_step_index
        uuid current_dept_id FK
        string status
        jsonb form_data "Dữ liệu E-Form"
        jsonb extracted_data "Dữ liệu AI OCR"
        string file_url "Ảnh/PDF trên S3"
    }
    APPROVALS {
        uuid id PK
        uuid document_id FK
        uuid actor_id FK
        string action
        int step_index "Bước trong workflow"
        uuid dept_id FK "Phòng ban xử lý"
    }
    NOTIFICATIONS {
        uuid id PK
        uuid user_id FK
        uuid doc_id FK
        string type
        bool is_read
        timestamp created_at
    }
```

---

### 1.1 Mô tả Mối Quan Hệ (Relationships)

- **`USERS (SV)` 1 → N `DOCUMENTS`**: Mỗi SV nộp nhiều đơn, mỗi đơn chỉ thuộc 1 SV (`student_id`).
- **`DEPARTMENTS` 1 → N `USERS (Staff)`**: Mỗi nhân sự bắt buộc có `dept_id` xác định phạm vi thẩm quyền.
- **`DOCUMENT_TYPES` 1 → N `DOCUMENTS`**: Master Data phân loại. Mỗi loại đơn quy định SLA, workflow, và form schema.
- **`DEPARTMENTS` 1 → N `DOCUMENTS`** (via `current_dept_id`): Inbox Queue — đơn đang nằm ở phòng nào.
- **`DOCUMENTS` 1 → N `APPROVALS`**: Audit trail — mọi action của Staff đều ghi nhật ký.
- **`USERS` 1 → N `APPROVALS`**: Truy vết ai thực hiện action nào.
- **`USERS` 1 → N `NOTIFICATIONS`**: Mỗi người dùng có danh sách thông báo riêng.
- **`DOCUMENTS` 1 → N `NOTIFICATIONS`**: Một hồ sơ có thể phát sinh nhiều thông báo trạng thái.

### 1.2 Cơ chế Định tuyến Động (Dynamic Workflow — CORE FEATURE)

> [!IMPORTANT]
> **Đây là chức năng cốt lõi của ứng dụng.** Admin cấu hình luồng đi cho từng loại đơn. Hệ thống tự động đẩy đơn qua đúng các phòng ban theo thứ tự đã cấu hình.

**Nguyên lý hoạt động:**

```
Admin tạo "Đơn xin nghỉ vắng thi" với workflow_steps:
  Bước 0: Phòng Đào Tạo (STAFF xác minh)
  Bước 1: Khoa CNTT (APPROVER phê duyệt)
  Bước 2: Ban Giám Hiệu (APPROVER ký duyệt cuối)
```

```
SV nộp đơn → current_step_index = 0, current_dept_id = "Phòng Đào Tạo"
  └ Staff Phòng ĐT nhấn APPROVE
      → current_step_index = 1, current_dept_id = "Khoa CNTT"  
        └ Approver Khoa CNTT nhấn APPROVE
            → current_step_index = 2, current_dept_id = "Ban Giám Hiệu"
              └ Approver BGH nhấn APPROVE
                  → APPROVED_FINAL (hoàn thành)
```

**Dữ liệu cần có để cấu hình:**
1. **Danh sách phòng ban** (`departments`) — Admin phải tạo trước.
2. **Loại đơn** (`document_types`) — Admin tạo loại đơn, đặt tên + SLA.
3. **Workflow steps** — Admin kéo thả phòng ban vào luồng, sắp xếp thứ tự.

---

## 2. Đặc tả Chi tiết Tables (Detailed Schema)

### 2.1 Bảng `departments` (Quản lý đơn vị tổ chức)

*Admin PHẢI tạo phòng ban trước khi cấu hình workflow. Đây là bảng nền tảng.*

| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | UUID | Primary Key, default uuid4 | Mã định danh phòng ban |
| `name` | String(100) | Not Null, Unique | Tên đơn vị (Vd: Phòng Đào tạo, Khoa CNTT) |
| `code` | String(20) | Not Null, Unique | Mã rút gọn (Vd: PDT, FIT) |
| `type` | Enum | Not Null | `OFFICE` (Phòng) hoặc `FACULTY` (Khoa) |
| `created_at` | Timestamp | Default NOW() | |

### 2.2 Bảng `users` (Quản lý định danh chung)

> [!IMPORTANT]
> **Quy tắc gắn phòng ban (Department Binding):**
> - `STAFF` và `APPROVER` **BẮT BUỘC** có `dept_id`. Backend reject nếu Admin tạo user STAFF/APPROVER mà không gán phòng ban.
> - `dept_id` quyết định nhân viên đó **chỉ có thể nhìn thấy và xử lý** những đơn có `documents.current_dept_id` = `users.dept_id`.
> - Mỗi nhân viên thuộc đúng 1 phòng ban. Khi Admin đổi phòng ban cho nhân viên, nhân viên đó sẽ không còn thấy đơn cũ nữa (vì `current_dept_id` đã không khớp).

| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | UUID | Primary Key, server default `uuid_generate_v4()` | Mã người dùng. DB tự sinh UUID từ migration `0003`. |
| `student_id` | String(50) | Unique, Indexed, Nullable | Mã sinh viên. Có thể null với STAFF/APPROVER/ADMIN. |
| `full_name` | String(255) | Not Null | Họ và tên đầy đủ |
| `email` | String(255) | Not Null, Unique, Indexed | Email đăng nhập |
| `hashed_password` | String(255) | Not Null | bcrypt hash |
| `role` | Enum | Not Null, Default `STUDENT` | `STUDENT`, `STAFF`, `APPROVER`, `ADMIN` |
| `status` | Enum | Default `ACTIVE` | `ACTIVE`, `INACTIVE`, `LOCKED` |
| `dept_id` | UUID | FK → departments, Nullable | **Bắt buộc nếu role = STAFF/APPROVER**. null cho STUDENT/ADMIN. |
| `current_dept_id` | UUID | FK → departments, Nullable | Phòng ban đang tác nghiệp hiện tại của STAFF/APPROVER. |
| `created_at` | Timestamp | Default NOW() | |
| `updated_at` | Timestamp | Default NOW() | |
| `last_login_at` | Timestamp | Nullable | Thời điểm đăng nhập gần nhất |

### 2.3 Bảng `document_types` (Cấu hình Loại Đơn — ADMIN CONFIG CENTER)

> [!IMPORTANT]
> **Bảng này là trung tâm cấu hình động của toàn hệ thống.**
> Admin cấu hình 3 thứ cho mỗi loại đơn: SLA, luồng workflow, và form schema.
> Hệ thống **không hardcode** bất kỳ loại đơn hay luồng xử lý nào.

| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | UUID | Primary Key | |
| `name` | String(100) | Not Null, Unique | Tên loại đơn (Vd: Đơn xin nghỉ vắng thi) |
| `description` | Text | Nullable | Mô tả chi tiết cho SV và Staff biết đơn này dùng khi nào |
| `sla_hours` | Integer | Not Null, Default 48 | Thời gian tối đa giải quyết (giờ). SLA chung cho cả luồng. |
| `is_active` | Boolean | Default `true` | Admin có thể tạm ẩn loại đơn không cho SV nộp |
| `allow_scan` | Boolean | Default `true` | Cho phép SV nộp bằng cách upload ảnh/PDF (Luồng SCAN) |
| `allow_eform` | Boolean | Default `true` | Cho phép SV nộp bằng Dynamic E-Form (Luồng EFORM) |
| `workflow_steps` | JSONB | Not Null | **Cấu hình luồng N-bước** (xem chi tiết bên dưới) |
| `form_schema` | JSONB | Nullable | **Cấu hình Dynamic Form** cho Frontend render (xem chi tiết bên dưới) |
| `required_fields` | JSONB | Nullable | Danh sách fields bắt buộc AI phải extract ra khi OCR (Luồng SCAN) |
| `created_at` | Timestamp | Default NOW() | |
| `updated_at` | Timestamp | Default NOW(), application-managed | Backend cập nhật khi sửa cấu hình |

#### 2.3.1 Cấu trúc JSONB `workflow_steps` (Chi tiết)

```json
[
  {
    "step_index": 0,
    "dept_id": "uuid-phong-dao-tao",
    "dept_name": "Phòng Đào Tạo",
    "role": "STAFF",
    "action_label": "Xác minh hồ sơ",
    "auto_approve_if_ai_confident": false,
    "on_reject": {
      "action": "RETURN_TO_STUDENT",
      "reason_required": true
    }
  },
  {
    "step_index": 1,
    "dept_id": "uuid-khoa-cntt",
    "dept_name": "Khoa CNTT",
    "role": "APPROVER",
    "action_label": "Phê duyệt cấp Khoa",
    "auto_approve_if_ai_confident": false,
    "on_reject": {
      "action": "ROUTE_TO_STEP",
      "target_step_index": 0,
      "reason_required": true
    }
  },
  {
    "step_index": 2,
    "dept_id": "uuid-ban-giam-hieu",
    "dept_name": "Ban Giám Hiệu",
    "role": "APPROVER",
    "action_label": "Ký duyệt cuối cùng",
    "auto_approve_if_ai_confident": false,
    "on_reject": {
      "action": "ROUTE_TO_STEP",
      "target_step_index": 0,
      "reason_required": true
    }
  }
]
```

| Field trong JSON | Type | Mô tả |
|---|---|---|
| `step_index` | int | Thứ tự bước (0, 1, 2...) — FSM dùng để routing |
| `dept_id` | UUID string | FK tham chiếu đến `departments.id` |
| `dept_name` | string | Tên phòng ban (denormalize để hiển thị nhanh) |
| `role` | string | `STAFF` hoặc `APPROVER` — xác định quyền action |
| `action_label` | string | Nhãn hiển thị trên Timeline UI (Vd: "Xác minh hồ sơ") |
| `auto_approve_if_ai_confident` | boolean | Cờ dự phòng AI tương lai: tự duyệt nếu confidence > threshold |
| **`on_reject`** | **object** | **Cấu hình xử lý khi bước này TỪ CHỐI đơn** (xem bảng bên dưới) |

#### Cấu trúc `on_reject` (Cấu hình Xử lý Từ chối — CORE FEATURE)

> [!IMPORTANT]
> **Admin cấu hình được đơn bị từ chối sẽ đi đâu.** Thay vì luôn set `REJECTED` (terminal), hệ thống cho phép tùy biến luồng xử lý từ chối cho từng bước trong workflow.

| `on_reject.action` | Mô tả | Cần thêm field |
|---|---|---|
| `RETURN_TO_STUDENT` | Trả về SV để bổ sung/sửa đổi. Status → `NEEDS_UPDATE` | — |
| `ROUTE_TO_STEP` | Chuyển về một bước trước đó (Vd: quay về Phòng ĐT để xử lý lại) | `target_step_index` (int) |
| `ROUTE_TO_DEPT` | Gửi đến 1 phòng ban cụ thể (không nằm trong workflow gốc) | `target_dept_id` (UUID) |
| `TERMINAL_REJECT` | Từ chối hoàn toàn. Status → `REJECTED`. Không quay lại được. | — |

| `on_reject` sub-field | Type | Mô tả |
|---|---|---|
| `action` | string | **BẮt buộc.** Một trong 4 giá trị trên. |
| `target_step_index` | int | Chỉ dùng khi `action = ROUTE_TO_STEP`. Index của bước đích (phải < step_index hiện tại). |
| `target_dept_id` | UUID | Chỉ dùng khi `action = ROUTE_TO_DEPT`. FK → `departments.id`. |
| `reason_required` | boolean | Bắt buộc nhập lý do khi reject? (mặc định `true`). |

**Ví dụ các kịch bản Admin cấu hình:**

```
Kịch bản 1: BGH từ chối → quay về Phòng ĐT xử lý lại
  Bước 2 (BGH): on_reject = { action: "ROUTE_TO_STEP", target_step_index: 0 }
  → Đơn quay về Bước 0, current_dept_id = Phòng ĐT, status = ROUTED_STEP_0
  → Staff Phòng ĐT sẽ thấy lại đơn trên Dashboard + lý do reject

Kịch bản 2: Khoa CNTT từ chối → trả về SV bổ sung
  Bước 1 (Khoa): on_reject = { action: "RETURN_TO_STUDENT" }
  → status = NEEDS_UPDATE, SV nhận thông báo "Yêu cầu bổ sung"
  → SV sửa đơn → đơn quay lại Bước 1 (Khoa CNTT)

Kịch bản 3: Phòng ĐT từ chối → từ chối hoàn toàn
  Bước 0 (Phòng ĐT): on_reject = { action: "TERMINAL_REJECT" }
  → status = REJECTED, đơn kết thúc

Kịch bản 4: BGH từ chối → gửi về Phòng Công tác SV (không nằm trong workflow gốc)
  Bước 2 (BGH): on_reject = { action: "ROUTE_TO_DEPT", target_dept_id: "uuid-pctsv" }
  → current_dept_id = Phòng CTSV, status = PROCESSING
  → nhân viên PCTSV tiếp nhận, thông báo cho SV
```

> [!WARNING]
> **Ràng buộc khi Admin cấu hình workflow:**
> - `dept_id` PHẢI tồn tại trong bảng `departments`. Backend validate FK trước khi lưu.
> - Mỗi `step_index` phải unique và liên tục (0, 1, 2...).
> - Ít nhất 1 bước phải có `role = "APPROVER"` (phải có ai ký duyệt cuối).
> - Thay đổi workflow **KHÔNG ảnh hưởng** các đơn đang xử lý — chỉ áp dụng cho đơn mới.
> - `on_reject.target_step_index` PHẢI < `step_index` hiện tại (không được nhảy tới).
> - `on_reject.target_dept_id` (nếu dùng `ROUTE_TO_DEPT`) PHẢI tồn tại trong `departments`.
> - Nếu `on_reject` không được cấu hình, **mặc định là `TERMINAL_REJECT`** (để tương thích ngược với hệ thống cũ).

#### 2.3.2 Cấu trúc JSONB `form_schema` (Chi tiết)

```json
{
  "title": "Đơn Xin Nghỉ Vắng Thi",
  "description": "Sinh viên điền đầy đủ thông tin bên dưới",
  "fields": [
    {
      "id": "f1",
      "type": "SHORT_TEXT",
      "label": "Họ và tên",
      "required": true,
      "max_length": 150,
      "placeholder": "Nguyễn Văn A"
    },
    {
      "id": "f2",
      "type": "DROPDOWN",
      "label": "Học kỳ",
      "required": true,
      "options": ["HK1 2025-2026", "HK2 2025-2026", "HK Hè 2026"]
    },
    {
      "id": "f3",
      "type": "PARAGRAPH",
      "label": "Lý do xin nghỉ",
      "required": true,
      "max_length": 1000
    },
    {
      "id": "f4",
      "type": "FILE_UPLOAD",
      "label": "Minh chứng (nếu có)",
      "required": false,
      "accept": ".pdf,.jpg,.png"
    }
  ]
}
```

Supported Field Types: `SHORT_TEXT`, `PARAGRAPH`, `SINGLE_CHOICE`, `MULTI_CHOICE`, `DROPDOWN`, `DATE`, `SCALE`, `FILE_UPLOAD`, `GRID_RADIO`, `GRID_CHECKBOX`.

#### 2.3.3 Cấu trúc JSONB `required_fields` (Cho AI OCR)

```json
{
  "fields": [
    { "key": "student_name", "label": "Họ tên sinh viên", "type": "string" },
    { "key": "student_id", "label": "Mã sinh viên", "type": "string" },
    { "key": "reason", "label": "Lý do", "type": "string" },
    { "key": "date_range", "label": "Thời gian nghỉ", "type": "date_range" }
  ]
}
```

---

### 2.4 Bảng `documents` (Hồ sơ thực tế của sinh viên)

> [!IMPORTANT]
> **Kiến trúc Ba Luồng Nộp Đơn (Triple Submission Path)**
>
> | | **Luồng SCAN** | **Luồng EFORM** | **Luồng FULL (đầy đủ nhất)** |
> |---|---|---|---|
> | **Cách nộp** | SV upload ảnh/PDF | SV điền form động | SV điền form **VÀ** upload ảnh |
> | **Cột populate** | `file_url` + AI columns | `form_data` | `form_data` **+** `file_url` + AI columns |
> | **Ai xử lý** | AI Worker → OCR | Zod + Backend validator | Zod + Backend validator **+** AI Worker |
> | **Trạng thái ban đầu** | `PENDING_AI` | `SUBMITTED` | `PENDING_AI` (chờ AI xong mới route) |
> | **Khi nào dùng** | Đơn giấy scan | Đơn điện tử thuần | Đơn cần cả dữ liệu điền LẪN bản scan |
>
> Cột `submission_type` xác định luồng nào đang active.
> Admin kiểm soát luồng nào được phép thông qua `document_types.allow_scan` và `document_types.allow_eform`.

| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | UUID | Primary Key | |
| `student_id` | UUID | FK → users, Indexed | SV tạo đơn |
| `doc_type_id` | UUID | FK → document_types | Tham chiếu loại đơn (lấy workflow + form schema) |
| `submission_type` | Enum | Not Null | **`SCAN`** / **`EFORM`** / **`FULL`** — xác định luồng xử lý |
| | | | |
| **— Workflow State (FSM) —** | | | |
| `current_step_index` | Integer | Default 0 | Bước hiện tại trong `workflow_steps` |
| `current_dept_id` | UUID | FK → departments | Đơn đang nằm tại Phòng/Khoa nào (cập nhật động) |
| `status` | Enum | Indexed, Not Null | Trạng thái FSM hiện tại (xem bảng enum bên dưới) |
| | | | |
| **— Pessimistic Lock —** | | | |
| `locked_by_id` | UUID | FK → users, Nullable | Staff đang giữ đơn (Claim). NULL = chưa ai nhận |
| `locked_at` | Timestamp | Nullable | Thời điểm claim |
| | | | |
| **— SLA —** | | | |
| `sla_deadline` | Timestamp | Indexed | `created_at + sla_hours`. Tính tự động lúc tạo. |
| | | | |
| **— [SCAN + FULL] Ảnh & AI —** | | | |
| `file_url` | String(2000) | Nullable | URL trên S3/MinIO. Có khi `SCAN` hoặc `FULL`. |
| `file_name` | String(500) | Nullable | Tên file gốc |
| `file_size` | Integer | Nullable | Dung lượng (bytes) |
| `content_type` | String(100) | Nullable | MIME type (image/jpeg, application/pdf) |
| `ocr_raw_text` | Text | Nullable | Toàn văn OCR. Chỉ khi SCAN/FULL. |
| `ai_confidence` | Float | Nullable | 0.0–1.0. Chỉ khi SCAN/FULL. |
| `extracted_data` | JSONB | Nullable | Dữ liệu AI bóc tách {student_name, reason...}. Hiện chưa có GIN index ở DB. |
| | | | |
| **— [EFORM + FULL] Dynamic Form —** | | | |
| `form_data` | JSONB | Nullable | Payload SV điền qua Dynamic E-Form. Hiện chưa có GIN index ở DB. |
| | | | |
| **— Metadata chung —** | | | |
| `external_context` | JSONB | Nullable | Dữ liệu ERP/SIS snapshot lúc nộp |
| `created_at` | Timestamp | Indexed | |
| `updated_at` | Timestamp | Application-managed | Backend cập nhật khi hồ sơ thay đổi |

**Bảng `status` enum:**

| Status | Áp dụng luồng | Mô tả |
|---|---|---|
| `SUBMITTED` | EFORM | SV vừa nộp, chờ route vào bước 0 |
| `PENDING_AI` | SCAN, FULL | Chờ AI Worker xử lý OCR |
| `PENDING_REVIEW_MANUAL` | SCAN, FULL | AI confidence < threshold, Staff gán tay |
| `INVALID_IMAGE_REJECTED` | SCAN, FULL | Ảnh mờ/sai, AI reject thẳng |
| `ROUTED_STEP_0..9` | Tất cả | Đơn đang ở bước N trong workflow |
| `PROCESSING` | Tất cả | Staff đã claim, đang xem xét |
| `NEEDS_UPDATE` | Tất cả | Staff yêu cầu SV bổ sung |
| `APPROVED_FINAL` | Tất cả | ✅ Hoàn thành — đã qua tất cả bước |
| `REJECTED` | Tất cả | ❌ Bị từ chối |

---

### 2.5 Bảng `approvals` (Lịch sử xử lý — Audit Trail)

*Mỗi hành động của Staff/Approver tạo 1 row. Không bao giờ UPDATE hay DELETE.*

| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | UUID | Primary Key | |
| `document_id` | UUID | FK → documents, Indexed | Đơn nào |
| `actor_id` | UUID | FK → users | Ai thực hiện |
| `action` | Enum | Not Null | `VERIFIED`, `APPROVED`, `REJECTED`, `REQUEST_REVISION`, `TRANSFERRED` |
| `step_index` | Integer | Not Null | Bước nào trong workflow (0, 1, 2...) — để biết action ở đâu |
| `dept_id` | UUID | FK → departments, Nullable | Action xảy ra tại phòng ban nào |
| `comment` | Text | Nullable | Ghi chú (BẮT BUỘC khi REJECT / REQUEST_REVISION) |
| `previous_status` | String(30) | Not Null | Trạng thái TRƯỚC khi action |
| `new_status` | String(30) | Not Null | Trạng thái SAU khi action |
| `created_at` | Timestamp | Default NOW() | Thời điểm action |

> [!TIP]
> Bổ sung `step_index`, `dept_id`, `previous_status`, `new_status` so với bản cũ. Giúp truy vết chính xác: "Ai đã làm gì, ở bước nào, tại phòng nào, trạng thái chuyển từ đâu sang đâu".

---

### 2.6 Bảng `notifications` (Thông báo trong ứng dụng)

*Được thêm ở migration `0004` để thay mock data bằng dữ liệu DB thật cho `/api/v1/notifications`.*

| Column Name | Data Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | UUID | Primary Key, server default `gen_random_uuid()` | Mã thông báo |
| `user_id` | UUID | FK → users, Not Null, Indexed, `ON DELETE CASCADE` | Người nhận thông báo |
| `doc_id` | UUID | FK → documents, Nullable, `ON DELETE SET NULL` | Hồ sơ liên quan nếu có |
| `type` | String(50) | Not Null | Loại thông báo. Hiện DB lưu dưới dạng `VARCHAR`, không dùng PG enum. |
| `title` | String(500) | Not Null | Tiêu đề hiển thị |
| `body` | String(2000) | Not Null | Nội dung thông báo |
| `is_read` | Boolean | Not Null, Default `false` | Trạng thái đã đọc/chưa đọc |
| `created_at` | Timestamp | Not Null, Default NOW(), Indexed | Thời điểm tạo |

---

## 3. Luồng Dữ liệu End-to-End (Data Flow)

### 3.1 Admin Cấu hình (Trước khi SV nộp đơn)

```
Bước 1: Admin tạo Departments (Phòng ĐT, Khoa CNTT, BGH...)
         ┕ POST /api/v1/admin/departments

Bước 2: Admin tạo DocumentType "Đơn xin nghỉ vắng thi"
         ┕ POST /api/v1/admin/document-types
         ┕ Body: { name, sla_hours: 48, allow_scan: true, allow_eform: true }

Bước 3: Admin cấu hình Workflow cho loại đơn vừa tạo
         ┕ PUT /api/v1/admin/document-types/{id}/workflow
         ┕ Body: { workflow_steps: [{dept_id: "PĐT", role: "STAFF"}, {dept_id: "KCNTT", role: "APPROVER"}] }

Bước 4: Admin cấu hình Form Schema (nếu cho phép E-Form)
         ┕ PATCH /api/v1/admin/document-types/{id}
         ┕ Body: { form_schema: { fields: [...] } }
```

### 3.2 SV Nộp đơn — Luồng FULL (điền form + upload ảnh)

```
1. SV chọn loại đơn → FE load document_type.form_schema + document_type.allow_scan
2. SV điền Dynamic E-Form (validate bằng Zod client-side)
3. SV upload ảnh đơn gốc
4. FE gửi: POST /api/v1/documents/upload (multipart)
   Body: { doc_type_id, form_data: JSON, file: Binary, submission_type: "FULL" }
5. Backend:
   a. Validate form_data chống lại form_schema → 422 nếu lỗi
   b. Upload file → MinIO/S3 → lưu file_url
   c. Tạo Document(status=PENDING_AI, submission_type=FULL)
   d. Enqueue Redis job cho AI Worker
6. [AI Worker tương lai]:
   a. OCR file → ocr_raw_text
   b. Extract structured data → extracted_data
   c. Set ai_confidence
   d. Nếu confidence ≥ 0.8 → auto-route: status=ROUTED_STEP_0, current_dept_id = workflow_steps[0].dept_id
   e. Nếu confidence < 0.8 → status=PENDING_REVIEW_MANUAL
7. Staff Phòng ĐT thấy đơn trên Swimlane Dashboard → Claim → PROCESSING
8. Staff APPROVE → FSM chuyển sang bước 1 → current_dept_id = Khoa CNTT
9. Approver Khoa APPROVE → APPROVED_FINAL
```

### 3.3 SV Nộp đơn — Luồng EFORM (chỉ điền form)

```
1. SV điền form → FE validate → POST /api/v1/documents/e-form
   Body: { doc_type_id, form_data: JSON, submission_type: "EFORM" }
2. Backend validate form_data vs form_schema → 422 nếu lỗi
3. Tạo Document(status=SUBMITTED, submission_type=EFORM)
4. Auto-route: status=ROUTED_STEP_0, current_dept_id = workflow_steps[0].dept_id
5. Staff thấy trên Dashboard → Claim → APPROVE → ... → APPROVED_FINAL
```

---

## 4. Indexes & Tối Ưu (Performance)

| # | Loại Index | Cột / Biểu thức | Mục đích |
|---|---|---|---|
| 1 | **B-Tree** | `users.email` | Đăng nhập và tra cứu user theo email |
| 2 | **B-Tree** | `users.student_id` | Tra cứu mã sinh viên |
| 3 | **B-Tree** | `departments.name` | Tìm phòng ban theo tên |
| 4 | **B-Tree** | `departments.code` | Tìm phòng ban theo mã |
| 5 | **B-Tree** | `documents.student_id` | SV xem hồ sơ của mình |
| 6 | **B-Tree** | `documents.doc_type_id` | Lọc theo loại đơn |
| 7 | **B-Tree** | `documents.current_dept_id` | Inbox theo phòng ban hiện tại |
| 8 | **B-Tree** | `documents.status` | Lọc trạng thái xử lý |
| 9 | **B-Tree** | `documents.sla_deadline` | Sắp xếp và cảnh báo quá hạn |
| 10 | **B-Tree** | `documents.created_at` | Danh sách hồ sơ mới nhất |
| 11 | **Composite B-Tree** | `(current_dept_id, status, sla_deadline)` | Dashboard xử lý hồ sơ của staff |
| 12 | **B-Tree** | `documents.submission_type` | Thống kê SCAN/EFORM/FULL |
| 13 | **B-Tree** | `document_types.is_active` | Chỉ hiển thị loại đơn đang mở |
| 14 | **B-Tree** | `approvals.document_id` | Load audit trail theo hồ sơ |
| 15 | **B-Tree** | `approvals.created_at` | Audit theo thời gian |
| 16 | **B-Tree** | `notifications.user_id` | Lấy notification theo người dùng |
| 17 | **B-Tree** | `notifications.created_at` | Notification mới nhất trước |

> [!NOTE]
> Các cột JSONB như `documents.extracted_data`, `documents.form_data`, `document_types.form_schema` hiện **chưa có GIN index** trong các migration `0001`–`0004`. Nếu cần search sâu trên JSONB ở production, nên bổ sung migration riêng.

---

## 5. Ràng buộc Toàn vẹn Dữ liệu (Data Integrity Rules)

### 5.1 Constraint cứng (DB-level)
| Rule | Enforcement | Mô tả |
|---|---|---|
| FK `users.current_dept_id` → `departments.id` | DB constraint | Phòng ban tác nghiệp hiện tại phải hợp lệ |
| FK `documents.doc_type_id` → `document_types.id` | DB constraint | Đơn phải thuộc 1 loại đơn hợp lệ |
| FK `documents.current_dept_id` → `departments.id` | DB constraint | Đơn phải nằm ở phòng ban hợp lệ |
| FK `documents.student_id` → `users.id` | DB constraint | Đơn phải thuộc 1 SV hợp lệ |
| FK `users.dept_id` → `departments.id` | DB constraint | Nhân viên phải thuộc phòng ban hợp lệ |
| FK `approvals.dept_id` → `departments.id` | DB constraint | Audit ghi lại phòng ban xử lý |
| FK `notifications.user_id` → `users.id` | DB constraint | Notification phải thuộc người dùng hợp lệ |
| FK `notifications.doc_id` → `documents.id` | DB constraint | Nếu gắn với hồ sơ thì hồ sơ phải tồn tại |
| `users.email`, `users.student_id`, `departments.name`, `departments.code`, `document_types.name` unique | DB constraint | Chống trùng dữ liệu master |
| `locked_by_id` unique per document | Không có unique constraint DB | Hiện đang được enforce ở tầng service/logic |

### 5.2 Quy tắc nghiệp vụ (Backend-enforced)
| Rule | Enforcement | Mô tả |
|---|---|---|
| `users.dept_id` NOT NULL when role ∈ {STAFF, APPROVER} | Backend validate | Staff/Approver bắt buộc gắn phòng ban |
| `workflow_steps[].dept_id` ∈ `departments.id` | Backend validate | Mỗi bước workflow phải trỏ đúng phòng ban tồn tại |
| `form_data` validates against `form_schema` | Backend service | Server-side dual validation cho Luồng EFORM/FULL |
| `approval.comment` NOT NULL when REJECT | Backend service | FSM engine enforce |
| `document_types.is_active = true` | Backend service | SV chỉ nộp được loại đơn đang active |

### 5.3 Quy tắc phân quyền truy cập (Access Control — GROUND TRUTH)

> [!CAUTION]
> **ĐÂY LÀ PHẦN QUAN TRỌNG NHẤT CỦA TOÀN BỘ HỆ THỐNG.**
> Sai phân quyền = lộ dữ liệu sinh viên, vi phạm pháp luật bảo vệ dữ liệu cá nhân.
> Mọi AI Agent **BẮT BUỘC** đọc toàn bộ mục này trước khi viết BẤT KỲ query hay endpoint nào.

#### 5.3.1 Bảng Phân Quyền Tổng Hợp (Authorization Matrix)

| Thao tác | STUDENT | STAFF | APPROVER | ADMIN | Điều kiện IDOR |
|---|---|---|---|---|---|
| **Nộp đơn** (upload/e-form) | ✅ | ❌ | ❌ | ❌ | — |
| **Xem đơn của mình** | ✅ | ❌ | ❌ | ❌ | `doc.student_id == actor.id` |
| **Xem danh sách đơn phòng ban** | ❌ | ✅ | ✅ | ❌ | `doc.current_dept_id == actor.dept_id` |
| **Xem chi tiết 1 đơn** | ✅* | ✅* | ✅* | ✅ | `enforce_document_access()` |
| **Claim/Unclaim đơn** | ❌ | ✅ | ✅ | ❌ | `dept_id` khớp + `locked_by_id` check |
| **Approve/Reject đơn** | ❌ | ✅ | ✅ | ❌ | `dept_id` khớp + `step.role` khớp |
| **CRUD Departments** | ❌ | ❌ | ❌ | ✅ | — |
| **CRUD Document Types** | ❌ | ❌ | ❌ | ✅ | — |
| **CRUD Users** | ❌ | ❌ | ❌ | ✅ | Validate dept binding |
| **Xem Dashboard stats** | ❌ | ❌ | ❌ | ✅ | — |

> *\* Mỗi role có IDOR rule riêng — xem chi tiết bên dưới.*

#### 5.3.2 Quy tắc Truy vấn Dữ liệu theo Role (DB Query Patterns)

> [!IMPORTANT]
> **Backend PHẢI enforce các WHERE clause này ở mọi query.** Không bao giờ trả data ngoài phạm vi.

```sql
-- ══ STUDENT: Chỉ xem đơn của mình ════════════════════════════════════════
SELECT * FROM documents WHERE student_id = :actor_id;
-- KHÔNG BAO GIỜ: SELECT * FROM documents WHERE id = :doc_id (thiếu student_id filter!)

-- ══ STAFF/APPROVER: Chỉ xem đơn thuộc phòng ban mình ═══════════════════
SELECT * FROM documents WHERE current_dept_id = :actor_dept_id;
-- actor.dept_id lấy từ JWT token, KHÔNG từ query param!

-- ══ Staff Dashboard (Swimlane): Nhóm theo loại + SLA ═══════════════════
SELECT dt.name, d.*, 
       (d.created_at + INTERVAL '1 hour' * dt.sla_hours) AS sla_deadline,
       CASE WHEN NOW() > (d.created_at + INTERVAL '1 hour' * dt.sla_hours) 
            THEN true ELSE false END AS is_overdue
FROM documents d
JOIN document_types dt ON d.doc_type_id = dt.id
WHERE d.current_dept_id = :actor_dept_id           -- ← MANDATORY filter
  AND d.status NOT IN ('APPROVED_FINAL', 'REJECTED')
ORDER BY is_overdue DESC, sla_deadline ASC;

-- ══ Chi tiết 1 đơn (multi-role): Centralized IDOR check ═════════════════
-- Backend PHẢI gọi enforce_document_access(actor, doc) SAU khi load đơn:
--   STUDENT:  doc.student_id == actor.id       → 403 nếu không khớp
--   STAFF:    doc.current_dept_id == actor.dept_id → 403 nếu không khớp
--   APPROVER: doc.current_dept_id == actor.dept_id → 403 nếu không khớp
--   ADMIN:    luôn cho phép (xem, không duyệt)

-- ══ ADMIN: Xem tổng thống kê (không filter dept) ═══════════════════════
SELECT status, COUNT(*) FROM documents GROUP BY status;
```

#### 5.3.3 CHECK Constraint — dept_id Binding (đề xuất bổ sung)

```sql
-- Enforce trên PostgreSQL: STAFF/APPROVER phải có dept_id
ALTER TABLE users ADD CONSTRAINT chk_dept_binding
  CHECK (
    (role IN ('STUDENT', 'ADMIN') AND dept_id IS NULL)
    OR
    (role IN ('STAFF', 'APPROVER') AND dept_id IS NOT NULL)
  );
```

> [!WARNING]
> Constraint này **chưa có trong các migration hiện tại**. Nếu muốn enforce ở DB-level, cần thêm Alembic migration mới thay vì chạy tay.

#### 5.3.4 Quy tắc Admin Tạo/Sửa User (Business Logic)

| Tình huống | Quy tắc | Lỗi trả về |
|---|---|---|
| Tạo STAFF/APPROVER mà không gán `dept_id` | Reject | `422 — Nhân viên bắt buộc gán phòng ban` |
| Tạo STAFF/APPROVER với `dept_id` không tồn tại | Reject | `404 — Phòng ban không tồn tại` |
| Tạo STUDENT/ADMIN → backend tự set `dept_id = null` | Auto-fix | — |
| Đổi role STUDENT → STAFF mà không gán `dept_id` | Reject | `422 — Cần gán phòng ban khi đổi sang STAFF` |
| Đổi role STAFF → STUDENT | Auto-xóa `dept_id` | — |
| Đổi `dept_id` cho STAFF đang có đơn claim | Cho phép, unclaim tự động | `locked_by_id = null` cho các đơn cũ |

#### 5.3.5 Quy tắc FSM Action (Workflow)

| Hành động | Điều kiện 1 (Dept) | Điều kiện 2 (Role) | Điều kiện 3 (State) | Điều kiện 4 (Lock) |
|---|---|---|---|---|
| **Claim** | `doc.current_dept_id == actor.dept_id` | `actor.role == step.role` | `status ∈ ACTIONABLE` | `locked_by_id == null` |
| **Unclaim** | (đã claim) | — | — | `locked_by_id == actor.id` |
| **Approve** | `doc.current_dept_id == actor.dept_id` | `actor.role == step.role` | `status ∈ ACTIONABLE` | `locked_by_id == actor.id` |
| **Reject** | `doc.current_dept_id == actor.dept_id` | `actor.role == step.role` | `status ∈ ACTIONABLE` | `locked_by_id == actor.id` |
| **Request Revision** | `doc.current_dept_id == actor.dept_id` | `actor.role == step.role` | `status ∈ ACTIONABLE` | `locked_by_id == actor.id` |

```python
_ACTIONABLE_STATUSES = {
    PENDING_REVIEW_MANUAL, PROCESSING, NEEDS_UPDATE,
    ROUTED_STEP_0, ROUTED_STEP_1, ..., ROUTED_STEP_9
}
# Đơn APPROVED_FINAL, REJECTED, PENDING_AI → KHÔNG cho action
```

#### 5.3.6 Anti-Patterns — SAI LẦM NGHIÊM TRỌNG

> [!WARNING]
> **AI Agent viết code vi phạm bất kỳ điều nào sẽ bị reject ngay lập tức.**

| # | ❌ SAI | ✅ ĐÚNG |
|---|---|---|
| 1 | Query `documents` không filter `student_id` cho Student | Luôn thêm `WHERE student_id = actor.id` |
| 2 | Query `documents` không filter `current_dept_id` cho Staff | Luôn thêm `WHERE current_dept_id = actor.dept_id` |
| 3 | Nhận `dept_id` từ query param / request body cho Staff | Đọc `dept_id` từ JWT token (`user.dept_id`) |
| 4 | Tạo STAFF user mà không validate `dept_id` | Raise lỗi nếu thiếu + validate FK tồn tại |
| 5 | Cho Staff approve bước có `role=APPROVER` | Check `actor.role == workflow_steps[step].role` |
| 6 | Unclaim khi `locked_by_id != actor.id` | Chỉ owner mới được unclaim |
| 7 | Xóa/sửa record trong bảng `approvals` | `approvals` là immutable audit trail |
| 8 | Hard-code `REJECTED` khi reject | Luôn đọc `workflow_steps[step].on_reject` |
| 9 | Action trên đơn `APPROVED_FINAL` hoặc `REJECTED` | Check `status ∈ _ACTIONABLE_STATUSES` |
| 10 | Trả raw SQL / stack trace về cho client | Bắt, log, trả `AppException` chuẩn RFC 7807 |

#### 5.3.7 Ví dụ Minh họa End-to-End

```
═══ SETUP ═══════════════════════════════════════════════════════════

Admin cấu hình "Đơn xin nghỉ vắng thi":
  workflow_steps = [
    { step_index: 0, dept_id: AAA, role: STAFF,    on_reject: { action: RETURN_TO_STUDENT } },
    { step_index: 1, dept_id: BBB, role: APPROVER,  on_reject: { action: ROUTE_TO_STEP, target: 0 } },
    { step_index: 2, dept_id: CCC, role: APPROVER,  on_reject: { action: TERMINAL_REJECT } }
  ]

Admin tạo user:
  Nguyễn Văn A → role=STAFF,    dept_id=AAA (Phòng ĐT)       ✅
  Trần Văn B   → role=APPROVER, dept_id=BBB (Khoa CNTT)      ✅
  Lê Thị C     → role=APPROVER, dept_id=CCC (BGH)            ✅
  Phạm Văn D   → role=STAFF,    dept_id=null                 ❌ REJECT!
  Hoàng Văn E  → role=STUDENT,  dept_id=null                 ✅

═══ RUNTIME ═════════════════════════════════════════════════════════

1. SV Hoàng Văn E nộp đơn → doc.current_dept_id = AAA, step_index = 0

2. Nguyễn Văn A (STAFF, dept=AAA) mở Dashboard:
   → Query: WHERE current_dept_id = AAA → ✅ THẤY đơn
   → Claim → locked_by_id = A
   → Approve → step_index=1, current_dept_id=BBB, locked_by_id=null

3. Trần Văn B (APPROVER, dept=BBB) mở Dashboard:
   → Query: WHERE current_dept_id = BBB → ✅ THẤY đơn
   → Reject → đọc on_reject = ROUTE_TO_STEP(0)
   → step_index=0, current_dept_id=AAA, status=ROUTED_STEP_0
   → Đơn quay về Phòng ĐT kèm lý do reject

4. Nguyễn Văn A (STAFF, dept=AAA):
   → ✅ THẤY lại đơn + lý do reject từ Khoa CNTT
   → Claim → xử lý lại → Approve → step_index=1, current_dept_id=BBB

5. Trần Văn B approve → step_index=2, current_dept_id=CCC

6. Lê Thị C (APPROVER, dept=CCC) approve → APPROVED_FINAL ✅

═══ SECURITY CHECK ══════════════════════════════════════════════════

Tại bước 2: Nguyễn Văn A (dept=AAA) cố xem đơn ở Bước 1 (dept=BBB):
  → enforce_document_access(): AAA ≠ BBB → 403 Forbidden ✅ CHẶN

Tại bước 3: SV Hoàng Văn E cố xem đơn của SV khác:
  → doc.student_id ≠ actor.id → 403 Forbidden ✅ CHẶN

Tại bước 5: Nguyễn Văn A (STAFF) cố approve ở Bước 2 (role=APPROVER):
  → actor.role=STAFF ≠ step.role=APPROVER → 403 Forbidden ✅ CHẶN
```



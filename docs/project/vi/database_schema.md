# Lược đồ cơ sở dữ liệu

## Tổng quan

Dự án dùng PostgreSQL cho dữ liệu ứng dụng và chat persistence, Neo4j cho RAG retrieval/indexing.

## Schema ứng dụng PostgreSQL

### Quan hệ tổng quan

```mermaid
erDiagram
    DEPARTMENTS ||--o{ USERS : assigned_to
    DEPARTMENTS ||--o{ DOCUMENTS : current_owner
    DOCUMENT_TYPES ||--o{ DOCUMENTS : classifies
    USERS ||--o{ DOCUMENTS : submits
    USERS ||--o{ DOCUMENTS : locks
    DOCUMENTS ||--o{ APPROVALS : has_history
    USERS ||--o{ APPROVALS : acts
    DEPARTMENTS ||--o{ APPROVALS : records_step
    USERS ||--o{ NOTIFICATIONS : receives
    DOCUMENTS ||--o{ NOTIFICATIONS : references
    USERS ||--o{ CHAT_SESSIONS : owns
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
    CHAT_SESSIONS ||--o{ CHAT_AUDIT_LOGS : audits
```

## Bảng

### `departments`

Lưu phòng ban học vụ/hành chính.

| Column | Type | Ghi chú |
|---|---|---|
| `id` | UUID | Primary key. |
| `name` | string | Tên phòng ban unique/indexed. |
| `code` | string | Mã unique/indexed. |
| `type` | enum `departmenttype` | Ví dụ office/faculty. |
| `created_at` | datetime | Thời điểm tạo. |

### `users`

Lưu tất cả người dùng hệ thống.

| Column | Type | Ghi chú |
|---|---|---|
| `id` | UUID | Primary key, migration thêm DB default. |
| `email` | string | Định danh đăng nhập unique. |
| `hashed_password` | string | Password hash. |
| `full_name` | string | Tên hiển thị. |
| `role` | enum `userrole` | `STUDENT`, `STAFF`, `APPROVER`, `ADMIN`. |
| `status` | enum `userstatus` | `ACTIVE`, `INACTIVE`, `LOCKED`. |
| `student_id` | string nullable | Mã sinh viên khi có. |
| `dept_id` | UUID nullable | Phòng ban chính. |
| `current_dept_id` | UUID nullable | Ngữ cảnh phòng ban hiện tại. |
| `created_at` | datetime | Thời điểm tạo. |
| `updated_at` | datetime | Thời điểm cập nhật. |
| `last_login_at` | datetime nullable | Lần đăng nhập cuối. |

Quan hệ:

- `dept_id -> departments.id`.
- `current_dept_id -> departments.id`.
- User nộp hồ sơ và thực hiện approval action.

### `document_types`

Định nghĩa loại hồ sơ, workflow và metadata form động.

| Column | Type | Ghi chú |
|---|---|---|
| `id` | UUID | Primary key. |
| `name` | string | Tên loại hồ sơ unique. |
| `description` | text nullable | Mô tả. |
| `sla_hours` | integer | Thời gian xử lý mục tiêu. |
| `is_active` | boolean | Có public hay không. |
| `allow_scan` | boolean | Có cho upload file hay không. |
| `allow_eform` | boolean | Có cho e-form hay không. |
| `workflow_steps` | JSONB | Danh sách bước workflow có thứ tự. |
| `form_schema` | JSONB | Schema form động. |
| `required_fields` | JSONB | Trường bắt buộc/extraction fields. |
| `sample_markdown` | text nullable | Nội dung sample markdown legacy, có thể để trống. |
| `sample_markdown_url` | string nullable | URL file mẫu dùng cho luồng verify trực tiếp. |
| `sample_status` | string nullable | Trạng thái xử lý/sẵn sàng của sample. |
| `created_at` | datetime | Thời điểm tạo. |
| `updated_at` | datetime | Thời điểm cập nhật. |

### `documents`

Lưu hồ sơ sinh viên và trạng thái workflow.

| Column | Type | Ghi chú |
|---|---|---|
| `id` | UUID | Primary key. |
| `student_id` | UUID | FK tới user nộp hồ sơ. |
| `doc_type_id` | UUID | FK tới loại hồ sơ. |
| `current_dept_id` | UUID nullable | Phòng/khoa đang chịu trách nhiệm. |
| `locked_by_id` | UUID nullable | Reviewer đang claim hồ sơ. |
| `submission_type` | enum `submissiontype` | Kiểu nộp file/e-form. |
| `current_step_index` | integer | Con trỏ bước workflow. |
| `status` | enum `documentstatus` | Trạng thái hiện tại. |
| `locked_at` | datetime nullable | Thời điểm claim. |
| `sla_deadline` | datetime nullable | Deadline SLA. |
| `ai_confidence` | float nullable | Độ tin cậy AI. |
| `ocr_raw_text` | text nullable | Kết quả OCR. |
| `extracted_data` | JSONB nullable | Dữ liệu AI trích xuất. |
| `external_context` | JSONB nullable | Ngữ cảnh SIS/HRM/integration. |
| `file_url` | string nullable | Vị trí file upload. |
| `file_name` | string nullable | Tên file gốc. |
| `file_size` | integer nullable | Kích thước file. |
| `content_type` | string nullable | MIME type. |
| `form_data` | JSONB nullable | Payload e-form. |
| `created_at` | datetime | Thời điểm tạo. |
| `updated_at` | datetime | Thời điểm cập nhật. |

Index:

- `ix_documents_dept_status_sla(current_dept_id, status, sla_deadline)` dùng cho queue staff và sort SLA.

### `approvals`

Audit trail bất biến cho workflow transition.

| Column | Type | Ghi chú |
|---|---|---|
| `id` | UUID | Primary key. |
| `document_id` | UUID | FK tới hồ sơ. |
| `actor_id` | UUID | FK tới user thực hiện action. |
| `dept_id` | UUID nullable | Ngữ cảnh phòng ban. |
| `action` | enum `approvalaction` | Action workflow. |
| `step_index` | integer nullable | Bước workflow tại thời điểm action. |
| `previous_status` | enum/string nullable | Trạng thái trước action. |
| `new_status` | enum/string nullable | Trạng thái sau action. |
| `comment` | text nullable | Ghi chú reviewer. |
| `created_at` | datetime | Thời điểm action. |

### `notifications`

Thông báo hiển thị cho người dùng.

| Column | Type | Ghi chú |
|---|---|---|
| `id` | UUID | Primary key. |
| `user_id` | UUID | FK tới người nhận; cascade khi xóa user. |
| `doc_id` | UUID nullable | FK tới hồ sơ; set null khi xóa document. |
| `type` | string/enum | Loại thông báo. |
| `title` | string | Tiêu đề ngắn. |
| `body` | text | Nội dung. |
| `is_read` | boolean | Đã đọc hay chưa. |
| `created_at` | datetime | Thời điểm tạo. |

## Bảng chat

Các bảng chat được định nghĩa bằng migrations và dùng bởi AI worker để lưu session/history.

### `chat_sessions`

| Column | Ghi chú |
|---|---|
| `id` | Session ID. |
| `user_id` | Chủ session. |
| `agent_type` | Loại agent student/admin, thêm bởi migration. |
| `title` | Tiêu đề session tùy chọn. |
| `created_at`, `updated_at` | Timestamps. |

### `chat_messages`

| Column | Ghi chú |
|---|---|
| `id` | Message ID. |
| `session_id` | FK tới chat session. |
| `role` | `user` hoặc `assistant`. |
| `content` | Nội dung message. |
| `intent` | Intent đã detect/handle nếu có. |
| `created_at` | Timestamp. |

### `chat_audit_logs`

Lưu audit event của agent, confirmation tool/write action và metadata liên quan an toàn khi agent stack phát sinh.

## Enum

| Enum | Giá trị / mục đích |
|---|---|
| `userrole` | `STUDENT`, `STAFF`, `APPROVER`, `ADMIN`. |
| `userstatus` | `ACTIVE`, `INACTIVE`, `LOCKED`. |
| `departmenttype` | Loại phòng ban như office/faculty. |
| `documentstatus` | Vòng đời nộp/xét duyệt hồ sơ. |
| `approvalaction` | Action workflow như approve/reject/request revision/verify/transfer. |
| `submissiontype` | Nộp bằng file scan/upload hoặc e-form. |

## Timeline migration

| Revision | Mục đích |
|---|---|
| `0001_init` | Enum và bảng lõi: users, departments, document types, documents, approvals. |
| `0002_add_missing_columns` | Thêm submission type, form data, metadata document type, field trạng thái approval. |
| `0003_add_uuid_default_to_users_id` | Thêm UUID default cho `users.id`. |
| `0004_create_notifications_table` | Thêm notifications. |
| `0005_create_chat_tables` | Thêm chat sessions/messages. |
| `0006_create_chat_audit_logs` | Thêm chat audit logs. |
| `0007_add_agent_type_to_chat_sessions` | Thêm `agent_type`. |
| `0008_add_title_to_chat_sessions` | Thêm title cho chat session. |
| `0008_seed_document_type_form_schema` | Seed form schema mẫu. |
| `0009_add_sample_markdown_to_document_types` | Thêm metadata sample markdown. |
| `0010_merge_doc_types_and_chat_heads` | Merge migration heads. |

## Schema Neo4j cho RAG

Neo4j lưu chunks, entities, relationships và vector embeddings cho RAG.

### Nodes

| Label | Mục đích | Key properties |
|---|---|---|
| `Document` / `SourceDocument` | Metadata tài liệu nguồn. | `doc_id`, title/source fields. |
| `Chunk` | Đoạn nội dung search được. | `chunk_id`, `content`, `legal_path`, `keywords`, `embedding`. |
| `Entity` | Entity chuẩn hoá. | `entity_id`, `name`, `normalized_name`, `aliases`, `description`. |

### Relationships

| Relationship | Mục đích |
|---|---|
| `HAS_CHUNK` | Nối document với chunks. |
| `MENTIONS` | Nối chunk với entity được nhắc đến. |
| Semantic relation types | Quan hệ domain giữa entity, ví dụ `REQUIRES`, `APPLIES_TO`, `PART_OF`, `PROHIBITS`, `DEFINED_BY`, `HAS_THRESHOLD`, `RESPONSIBLE_FOR`, `AMENDS`, `RELATES_TO`. |

### Index và constraint

- Unique constraint cho document ID, chunk ID và entity ID.
- Full-text index trên chunk content, legal path và keywords.
- Full-text index trên entity names, aliases và descriptions.
- Vector index `chunk_embedding` dùng cosine similarity và embedding dimension cấu hình.

## Quy tắc sở hữu dữ liệu

- Sinh viên chỉ đọc `documents` của chính mình.
- Staff/approver chỉ xử lý hồ sơ gán cho phòng/bước workflow hiện tại của họ.
- Admin có quyền quản trị rộng.
- Chat session history scope theo owner.
- Internal callback yêu cầu shared backend API key.

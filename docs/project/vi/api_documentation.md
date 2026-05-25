# Tài liệu API

## Dịch vụ gốc

| Service | Base path | Mục đích |
|---|---|---|
| Backend API | `/api/v1` | Auth, quản trị, workflow hồ sơ, thông báo, tích hợp. |
| AI Worker | `/api/v1` | Student chat, admin/staff chat, RAG query. |

Backend cấu hình OpenAPI tại `/api/openapi.json`, Swagger UI tại `/api/docs`, ReDoc tại `/api/redoc`.

## Xác thực

Hầu hết endpoint cần header `Authorization: Bearer <access_token>`.

| Method | Path | Auth | Mô tả |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public | Đăng ký tài khoản sinh viên. |
| `POST` | `/api/v1/auth/login` | Public | Đăng nhập và nhận access/refresh token. |
| `POST` | `/api/v1/auth/refresh` | Public | Đổi refresh token lấy access token mới. |

### Model auth

- `LoginRequest`: email, password.
- `RegisterRequest`: email, password, họ tên, thông tin sinh viên tùy chọn.
- `TokenResponse`: access token, refresh token, token type, user context.

## Phòng ban

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/departments` | Public | Danh sách phòng ban public. |
| `GET` | `/api/v1/departments/{dept_id}` | Public | Chi tiết phòng ban public. |
| `POST` | `/api/v1/admin/departments` | Admin | Tạo phòng ban. |
| `GET` | `/api/v1/admin/departments` | Admin | Danh sách phòng ban có phân trang. |
| `GET` | `/api/v1/admin/departments/{dept_id}` | Admin | Lấy phòng ban theo ID. |
| `PUT` | `/api/v1/admin/departments/{dept_id}` | Admin | Cập nhật phòng ban. |
| `DELETE` | `/api/v1/admin/departments/{dept_id}` | Admin | Xóa phòng ban. |

## Loại hồ sơ

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/document-types` | Public | Danh sách loại hồ sơ active/public. |
| `GET` | `/api/v1/document-types/{doc_type_id}` | Public | Chi tiết loại hồ sơ public. |
| `GET` | `/api/v1/document-types/{doc_type_id}/sample/url` | Public | Lấy URL sample. |
| `POST` | `/api/v1/admin/document-types` | Admin | Tạo loại hồ sơ. |
| `GET` | `/api/v1/admin/document-types` | Admin | Danh sách loại hồ sơ có phân trang. |
| `GET` | `/api/v1/admin/document-types/{doc_type_id}` | Admin | Lấy loại hồ sơ theo ID. |
| `PUT` | `/api/v1/admin/document-types/{doc_type_id}` | Admin | Cập nhật metadata/form settings. |
| `PUT` | `/api/v1/admin/document-types/{doc_type_id}/workflow` | Admin | Cập nhật workflow. |
| `GET` | `/api/v1/admin/document-types/{doc_type_id}/sample/url` | Admin | Lấy sample URL. |
| `POST` | `/api/v1/admin/document-types/{doc_type_id}/sample` | Admin | Upload sample file. |
| `DELETE` | `/api/v1/admin/document-types/{doc_type_id}/sample` | Admin | Xóa sample file/metadata. |
| `PATCH` | `/api/v1/internal/doc-types/{doc_type_id}` | Internal API key | Callback từ AI worker cập nhật trạng thái xử lý/sẵn sàng của file mẫu. |

### Model loại hồ sơ

- `DocumentTypeCreate`: tên, mô tả, SLA, cờ scan/e-form, workflow/form fields.
- `DocumentTypeUpdate`: cập nhật một phần metadata.
- `WorkflowUpdateRequest`: danh sách bước workflow có thứ tự.
- `DocumentTypeRead`: dữ liệu đã lưu gồm workflow và form schema.
- `SampleUploadResponse`: trạng thái xử lý sample bất đồng bộ.

## Người dùng

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/admin/users` | Admin | Danh sách người dùng có phân trang/filter. |
| `POST` | `/api/v1/admin/users` | Admin | Tạo người dùng. |
| `GET` | `/api/v1/admin/users/{user_id}` | Admin | Lấy người dùng theo ID. |
| `PUT` | `/api/v1/admin/users/{user_id}` | Admin | Cập nhật thông tin, vai trò, trạng thái hoặc phòng ban. |

## Thống kê admin

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/admin/stats` | Admin | Số liệu dashboard và vận hành. |

## Hồ sơ

### Endpoint sinh viên

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `POST` | `/api/v1/documents/upload` | Student | Upload file với `doc_type_id` và `form_data` tùy chọn. |
| `POST` | `/api/v1/documents/e-form` | Student | Nộp e-form động. |
| `GET` | `/api/v1/documents/e-form/schema/{doc_type_id}` | Student | Lấy schema e-form của loại hồ sơ. |
| `GET` | `/api/v1/documents/my` | Student | Danh sách hồ sơ của sinh viên hiện tại. |
| `GET` | `/api/v1/documents/{document_id}` | Student/Staff/Approver/Admin | Chi tiết hồ sơ với kiểm tra quyền theo vai trò. |

`POST /api/v1/documents/e-form` nhận `multipart/form-data` gồm `doc_type_id`, JSON `form_data`, và file tùy chọn theo tên `file__{field_id}` cho các field schema `FILE_UPLOAD`. Giá trị FILE_UPLOAD chỉ được lưu từ file multipart do backend upload; URL do client tự gửi trong `form_data` bị bỏ qua và field bắt buộc sẽ fail validation nếu không có file upload tương ứng.

### Endpoint workflow staff/admin

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/documents/grouped` | Staff/Approver/Admin | Queue phòng/khoa nhóm theo loại hồ sơ. |
| `GET` | `/api/v1/documents/review-history` | Staff/Approver/Admin | Lịch sử xử lý có phân trang/filter. |
| `POST` | `/api/v1/documents/{document_id}/claim` | Staff/Approver/Admin | Claim hồ sơ để xử lý. |
| `DELETE` | `/api/v1/documents/{document_id}/claim` | Staff/Approver/Admin | Bỏ claim. |
| `POST` | `/api/v1/documents/{document_id}/workflow-action` | Staff/Approver/Admin | Thực hiện action workflow. |
| `PATCH` | `/api/v1/internal/documents/{document_id}` | Internal API key | Callback từ AI worker cập nhật OCR/extraction/analysis. |

### Model workflow action

`WorkflowActionRequest` gồm action, comment và metadata tùy action. Action hợp lệ do FSM/workflow quyết định, gồm approve, reject, request revision, verify và transfer khi được hỗ trợ.

## Thông báo

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/notifications` | Đã đăng nhập | Danh sách thông báo của người dùng hiện tại. |
| `PATCH` | `/api/v1/notifications/read-all` | Đã đăng nhập | Đánh dấu tất cả thông báo là đã đọc. |

## Tích hợp

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `GET` | `/api/v1/integrations/mock/student-sis/{student_id}` | Staff/Admin context | Tra cứu sinh viên từ mock SIS. |
| `GET` | `/api/v1/integrations/mock/staff-hrm/{staff_id}` | Admin/Staff context | Tra cứu nhân sự từ mock HRM. |

## AI Worker: Student chat

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `POST` | `/api/v1/student-chat/sessions` | Student | Tạo session chat. |
| `POST` | `/api/v1/student-chat/message` | Student | Gửi message không streaming. |
| `GET` | `/api/v1/student-chat/sessions/{session_id}/history` | Chủ session | Lấy lịch sử session. |
| `WS` | `/api/v1/student-chat/ws/{session_id}` | Chủ session | Chat streaming với JWT auth message đầu tiên và form HITL. |

### Event websocket student

- Client auth: `{ "type": "auth", "token": "<jwt>" }`.
- Server auth thành công: `auth_ok`.
- Server progress: `progress` với trạng thái hiển thị cho người dùng.
- Server stream: `stream` với token chunks thật từ agent/LLM.
- Server hoàn tất: `done`.
- Server yêu cầu form: `form_action` với form payload.
- Client gửi kết quả form: `form_result`.
- Lỗi: `error`.

## AI Worker: Admin/staff chat

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `POST` | `/api/v1/admin-chat/sessions` | Staff/Approver/Admin | Tạo chat session. |
| `POST` | `/api/v1/admin-chat/message` | Staff/Approver/Admin | Gửi message không streaming. |
| `POST` | `/api/v1/admin-chat/sessions/{session_id}/confirm` | Chủ session | Xác nhận hoặc huỷ write action đang chờ. |
| `GET` | `/api/v1/admin-chat/sessions/{session_id}/history` | Chủ session | Lấy lịch sử session. |
| `WS` | `/api/v1/admin-chat/ws/{session_id}` | Staff/Approver/Admin | Chat streaming với JWT auth message đầu tiên và confirmation frame. |

Staff/approver chat dùng scoped read tools với department context được AI worker bind phía server. Write action dành riêng cho admin trả metadata yêu cầu xác nhận trước khi thực thi. Frontend mở modal xác nhận, sau đó resume pending write qua confirm API chuyên dụng hoặc WebSocket confirmation frame thay vì gửi một chat message giả.

## AI Worker: RAG

| Method | Path | Vai trò | Mô tả |
|---|---|---|---|
| `POST` | `/api/v1/rag/query` | Đã đăng nhập + rate limit | Đặt câu hỏi retrieval-augmented. |

### Request RAG

```json
{
  "query": "Quy trình xin giấy xác nhận sinh viên như thế nào?",
  "session_id": "optional-session-id",
  "top_k": 8
}
```

### Response RAG

```json
{
  "answer": "...",
  "citations": [
    {
      "chunk_id": "uet-policy-001#chunk-3",
      "document_name": "Student Handbook",
      "legal_path": "Academic Procedures > Confirmation Letter",
      "page_start": 2,
      "page_end": 2
    }
  ],
  "metadata": {
    "candidate_count": 8,
    "text_candidate_count": 8,
    "reranked_count": 8,
    "context_chunk_count": 8,
    "graph_evidence_count": 2,
    "graph_status": "success",
    "graph_error_type": null,
    "rerank_status": "success",
    "rerank_error_type": null
  }
}
```

## Error model

Backend dùng FastAPI HTTP errors và một số wrapper `ErrorResponse`/`SuccessResponse`. Status thường gặp:

| Status | Ý nghĩa |
|---|---|
| `400` | Request không hợp lệ hoặc lỗi validation. |
| `401` | Thiếu/sai token. |
| `403` | Sai vai trò, ownership hoặc quyền session. |
| `404` | Không tìm thấy tài nguyên. |
| `409` | Conflict claim hoặc state. |
| `429` | Vượt rate limit. |
| `503` | Chat/RAG/storage/dependency tạm thời unavailable. |

## Ghi chú triển khai

- Backend routes đăng ký trong `apps/backend/app/api/v1/router.py` và `apps/backend/app/main.py`.
- AI worker routes đăng ký trong `apps/ai-worker/src/main.py`.
- Upload scan có sample file sẽ dispatch task `ai_worker.verify_document` với file upload và file mẫu tương ứng; upload scan chưa có sample file được lưu ở trạng thái `PENDING_REVIEW_MANUAL` để staff xử lý thủ công thay vì chặn submit.
- Callback file mẫu có thể đánh dấu `READY` chỉ từ `sample_markdown_url` nếu file mẫu gốc đã được xác nhận dùng được cho luồng verify trực tiếp.
- OpenAPI sinh tự động là contract runtime chính, nhưng cần kiểm tra schema của chat agent vì router return field và schema class hiện có dấu hiệu lệch nhau.

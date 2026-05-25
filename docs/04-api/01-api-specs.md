# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: API Specifications (Từ Tổng Quan Đến Chi Tiết)

**Người lập:** AI Software Design Engineer
**Framework/Chuẩn:** FastAPI, OpenAPI 3.0 / Swagger

---

## 1. Kiến trúc API Tổng Quan (High-Level Endpoints)

Dựa trên kiến trúc RESTful, hệ thống cung cấp các tài nguyên (Resources) chính thông qua các đường dẫn gốc (Root Paths) tương ứng:
- `/api/v1/auth/` : Quản lý bảo mật phiên đăng nhập, JWT tokens.
- `/api/v1/users/` : Quản lý hồ sơ người dùng, phân quyền (Admin module).
- `/api/v1/departments/` : Tra cứu và quản lý cơ cấu phòng ban, khoa.
- `/api/v1/documents/` : Cốt lõi nghiệp vụ upload đơn, danh sách, chi tiết.
- `/api/v1/documents/{id}/approval` : Endpoint cho nghiệp vụ State-machine chuyển đổi trạng thái của đơn.
- `/api/v1/ai/` : Các Endpoint nội bộ xử lý AI Inference (hoặc Background worker polling webhook).

Mọi kết nối API phải đi kèm Header:
`Authorization: Bearer <access_token>` (Trừ các endpoint public rẽ nhánh `/auth/login` và `/auth/register`).

---

## 2. Đặc tả Chi Tiết API (Detailed Specs)

### 2.1 Domain Auth & Tích hợp

#### **POST /api/v1/auth/register**
- **Purpose:** Đăng ký tài khoản sinh viên mới.
- **Auth:** Không yêu cầu token.
- **Request Body:**
```json
{
  "email": "sv@truong.edu.vn",
  "password": "StrongPass8",
  "full_name": "Nguyễn Văn A",
  "student_id": "20201234"
}
```
- **Validation Rules:**
  - `email`: bắt buộc, định dạng email hợp lệ.
  - `password`: bắt buộc, độ dài từ 8 đến 128 ký tự.
  - `full_name`: bắt buộc.
  - `student_id`: tùy chọn.
- **Response (201 Created):**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 1800,
  "user_id": 1,
  "email": "sv@truong.edu.vn",
  "full_name": "Nguyễn Văn A"
}
```
- **Error Handling:**
  - `429 Too Many Requests`: Rate limit đăng ký bị vượt.
  - `409 Conflict`: Email hoặc mã số sinh viên đã tồn tại.
  - `422 Unprocessable Entity`: Dữ liệu đầu vào không hợp lệ.

---

#### **POST /api/v1/auth/login**
- **Purpose:** Đăng nhập, cấp phát Access và Refresh tokens.
- **Auth:** Không yêu cầu token.
- **Request Body:**
```json
{
  "email": "sv123@truong.edu.vn",
  "password": "plain_password"
}
```
- **Response (200 OK):**
```json
{
  "access_token": "eyJhb...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 1800
}
```
- **Error Handling:**
  - `401 Unauthorized`: Sai email hoặc mật khẩu.
  - `403 Forbidden`: Tài khoản bị khóa hoặc không hoạt động.
  - `429 Too Many Requests`: Quá 5 lần thất bại liên tiếp, khóa 15 phút.

---

#### **POST /api/v1/auth/refresh**
- **Purpose:** Đổi `refresh_token` hợp lệ lấy `access_token` mới.
- **Auth:** Không yêu cầu Bearer header — token nằm trong body.
- **Request Body:**
```json
{
  "refresh_token": "eyJ..."
}
```
- **Response (200 OK):**
```json
{
  "access_token": "eyJhb...",
  "token_type": "bearer",
  "expires_in": 1800
}
```
- **Error Handling:**
  - `401 Unauthorized`: `refresh_token` không hợp lệ hoặc đã hết hạn.

### 2.2 Domain Department & Admin Builder (Cấu Hình Động)

#### **GET /api/v1/departments**
- **Purpose:** Lấy danh sách văn phòng Các khoa và Các phòng ban chức năng.
- **Query Params:** `type=OFFICE|FACULTY` (Tùy chọn lọc).

#### **POST /api/v1/admin/departments**
- **Purpose:** Admin tạo mới/sửa đổi Phòng Ban (Tạo dữ liệu tổ chức động theo thực tế Đại học).

#### **POST /api/v1/admin/document-types**
- **Purpose:** Admin tạo mới một biểu mẫu Đơn Từ mới.

#### **POST /api/v1/admin/users**
- **Purpose:** Admin tạo mới/sửa đổi Tài khoản Nhân viên, Giảng viên.
- **Security Logic:** Nếu payload tạo Role là `STAFF` hoặc `APPROVER` thì trường `dept_id` là BẮT BUỘC. Trả về `422 Validation Error` nếu vi phạm logic này.

#### **PUT /api/v1/admin/document-types/{id}/workflow**
- **Purpose:** Tích hợp **Dynamic N-Step Workflow Builder**. Admin lưu cấu hình luân chuyển đơn N-bước linh hoạt tùy biến.
- **Request Body (Mảng JSON `workflow_steps`):**
```json
[
  { 
    "step_index": 0, 
    "dept_id": "uuid_phong_dao_tao", 
    "role": "STAFF",
    "on_reject": { "action": "RETURN_TO_STUDENT" }
  },
  { 
    "step_index": 1, 
    "dept_id": "uuid_khoa_cntt", 
    "role": "APPROVER",
    "on_reject": { "action": "ROUTE_TO_STEP", "target_step_index": 0 }
  }
]
```

### 2.3 Domain Document Workflow (Cốt Lõi)

#### **POST /api/v1/documents/upload**
- **Purpose:** Người dùng thực hiện tải hồ sơ số hóa (Document Digitization).
- **Content-Type:** `multipart/form-data`
- **Payload:** `file` (Binary), `doc_type_id` (Tùy chọn nếu nộp thủ công trực tiếp, nếu null AI sẽ auto-classify).
- **Response (202 Accepted):** (Do quy trình xử lý OCR và định danh LLM có độ trễ nhất định (~5s-10s), hệ thống phản hồi dưới dạng cơ chế bất đồng bộ - Asynchronous).
```json
{
  "status": "PENDING_AI",
  "document_id": 1234,
  "file_url": "http://localhost:9000/ai20k-documents/documents/10/20260414_abcd1234.pdf",
  "message": "Document received and queued for processing"
}
```

#### **GET /api/v1/documents**
- **Purpose:** Lấy danh sách đơn (Phục vụ Dashboard cho Sinh viên hoặc Nhân viên).
- **Authorization:**
  - Nếu role `STUDENT`: Chỉ trả về danh sách đơn bản thân nộp.
  - Nếu vai trò cấp cao (STAFF): Hệ thống trả về danh sách hồ sơ thuộc quyền thụ lý của đơn vị công tác tương ứng (`current_dept_id`).
- **Phân nhóm & Sắp xếp (Grouping & Sorting):** API triển khai cơ chế phân nhóm theo loại biểu mẫu (GroupBy `doc_type_id`) và sắp xếp theo mức độ ưu tiên thời gian (OrderBy `sla_deadline` ASC). Hồ sơ quá hạn hoặc có chỉ số ưu tiên cao sẽ được đẩy lên vị trí dẫn đầu hàng đợi.
- **Query Params:** `status`, `from_date`, `to_date`, `is_claimed` (True/False - lọc bộ chưa ai nhận), `page`, `size`.
- **Response (200 OK):**
```json
{
  "items": [
    {
      "id": 1234,
      "doc_type_id": 1,
      "document_type_name": "Don xin chung nhan sinh vien",
      "file_name": "don_xin.pdf",
      "status": "PENDING_AI",
      "created_at": "2026-04-14T05:10:00Z",
      "updated_at": "2026-04-14T05:10:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "size": 20
}
```

#### **GET /api/v1/documents/{document_id}**
- **Purpose:** Xem chi tiết đơn kèm thông tin AI bóc tách và tiến trình xử lý luồng N-bước.
- **Security Check:** Middleware bắt buộc kiểm tra: Nếu `role == STUDENT`, `student_id` gốc của đơn phải khớp tuyệt đối với `Token JWT`. Trả về `403 Forbidden` nếu cố ý xem đơn của người khác.
- **Response (200 OK):**
```json
{
  "id": 1234,
  "doc_type_id": 1,
  "document_type_name": "Don xin chung nhan sinh vien",
  "file_name": "don_xin.pdf",
  "file_url": "http://localhost:9000/ai20k-documents/documents/10/20260414_abcd1234.pdf",
  "status": "PROCESSING",
  "workflow_progress": {
     "current_step": 1,
     "total_steps": 3,
     "current_dept_name": "Văn phòng Khoa CNTT"
  },
  "ai_analysis": {
     "confidence": 92.5,
     "extracted_data": {
         "name": "Nguyễn Văn A"
     }
  },
  "routing_history": [
      {
         "dept_name": "Phòng Y Tế",
         "action": "Đã duyệt, chuyển hồ sơ qua bước 2",
         "timestamp": "2026-04-09T08:00:00Z"
      }
  ]
}
```

Lưu ý triển khai MVP hiện tại:
- Nếu `document_types` chưa tích hợp đầy đủ, backend vẫn phải trả `document_type_name` bằng fallback ổn định.
- Nếu `approvals` hoặc dữ liệu AI chưa sẵn sàng, backend vẫn trả đúng shape với `ai_analysis: null` và `routing_history: []`.

#### **POST /api/v1/documents/{document_id}/claim**
- **Purpose:** (Cơ chế khóa bi quan - Pessimistic Lock). Chuyên viên thực hiện thao tác **Tiếp nhận xử lý (Claim)**. Hệ thống sẽ gán định danh người dùng vào thuộc tính `locked_by_id`. Trả về lỗi `409 Conflict` nếu hồ sơ đã được tiếp nhận bởi chuyên viên khác.
- **Response:** (200 OK) Cập nhật trạng thái và khóa đơn thành công.

#### **POST /api/v1/documents/{document_id}/unclaim**
- **Purpose:** Chuyên viên thực hiện hoàn trả hồ sơ (Unclaim) về hàng đợi xử lý chung trong trường hợp hồ sơ không thuộc thẩm quyền giải quyết.


#### **POST /api/v1/documents/{document_id}/workflow-action**
- **Purpose:** Thực thi các tác vụ phê duyệt, bác bỏ hoặc yêu cầu hiệu đính (Human-in-the-loop). FSM Engine dựa trên cấu trúc `workflow_steps` để xử lý hệ quả:
  - `APPROVE`: Tự động Route sang bước tiếp theo, hoặc đánh dấu `APPROVED_FINAL` nếu là bước chót.
  - `REJECT`: Gọi cấu hình `on_reject` của Admin (Terminal Reject / Đưa về cho SV cập nhật / Đẩy ngược luồng về phòng ban trước).
  - `REQUEST_REVISION`: Đưa đơn về trạng thái `NEEDS_UPDATE` để SV nộp lại bằng chứng bổ sung.
- **Security Check:** API kiểm tra khắt khe `actor.dept_id == doc.current_dept_id` (Department RBAC) và `actor.role == workflow_steps[current_step_index].role`.
- **Request Body:**
```json
{
   "action": "REJECT", 
   "comment": "Ảnh bằng lái xe quá mờ, vui lòng nộp lại hệ thống!"
}
```
- **Response:** (200 OK) Cập nhật Data Base (`current_dept_id`, `status`), kích hoạt Event hệ thống (Email + Notification) và nhả lock (`locked_by_id = null`).

### 2.4 Domain Integrations (Mock API Gateway)

Các điểm cuối (Endpoints) tích hợp này được kích hoạt bởi AI Worker nhằm cung cấp dữ liệu ngữ cảnh phục vụ quá trình suy luận của mô hình (Model Inference Context), mô phỏng môi trường tích hợp SIS/ERP thực tế.

#### **GET /api/v1/integrations/mock/student-sis/{mssv}**
- **Purpose:** Lấy tình trạng học vụ, GPA, nợ học phí của SV.
- **Response:**
```json
{
  "mssv": "20201234",
  "tuition_debt": 0,
  "attendance_violation": false,
  "gpa": 3.2
}
```

#### **GET /api/v1/integrations/mock/staff-hrm/{staff_id}**
- **Purpose:** Tra cứu ngày phép còn lại, lịch họp của nhân sự.

---

## 3. Xử lý Lỗi (Error Handling Convention)

Hệ thống tuân thủ mô hình RFC 7807 (Problem Details for HTTP APIs). Mọi lỗi đều có định dạng chuẩn:

```json
{
  "error_code": "AI_OCR_FAILED",
  "message": "Không thể nhận diện nội dung bức ảnh, ảnh bị mờ. Vui lòng chụp lại.",
  "status_code": 422,
  "timestamp": "2026-04-09T..."
}
```

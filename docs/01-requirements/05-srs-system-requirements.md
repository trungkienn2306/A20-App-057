# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Đặc tả Hệ thống — System Requirements Specification (SRS)

**Người lập:** AI Software Design Engineer
**Tiêu chuẩn định dạng:** Chuyên nghiệp / ISO/IEC/IEEE 29148 Traceability
**Trạng thái:** Future-Ready (Đã bao gồm định hướng AI Phase 2)

---

## 1. Giới thiệu (Introduction)

### 1.1 Mục đích (Purpose)
Tài liệu SRS này xác định các kiến trúc hệ thống, ràng buộc công nghệ (constraints) và đặc tả chức năng kỹ thuật chi tiết của giải pháp **Xử Lý Đơn Từ Tự Động**. Đây là cơ sở cốt lõi phục vụ quá trình kiểm thử đơn vị (unit testing) và thiết kế tích hợp hệ thống (system integration design). Tài liệu này kế thừa thông tin từ [PRD], [Database Schema], [API Specs] và [AI Pipelines].

### 1.2 Phạm vi hệ thống (Scope)
Hệ thống là giải pháp số hóa điểm tiếp nhận tập trung (virtualized one-stop service center) dành cho khối giáo dục đại học. Hệ thống ứng dụng các công nghệ trí tuệ nhân tạo (Tesseract OCR, Vision LLM, Entity Extraction) nhằm phân tích tệp tin số hóa, tự động định tuyến quy trình (workflow routing) dựa trên cấu hình cơ sở dữ liệu và tích hợp dữ liệu ngoại vi thông qua Mock API.

---

## 2. Ràng Buộc Kiến Trúc & Dữ Liệu (Architectural Constraints)

### 2.1 Cấu trúc Monorepo
- Toàn bộ mã nguồn phải được quản lý chung một tệp Git (Monorepo architecture) phân mảng:
  - `apps/frontend/`: Next.js Web Client.
  - `apps/backend/`: FastAPI Server lõi.
  - `apps/ai-worker/`: Celery/Python worker độc lập.

### 2.2 Ràng buộc Lưu trữ (Database & Storage)
- **Cơ sở dữ liệu Quan Hệ:** PostgreSQL là nguồn sự thật duy nhất (Single Source of Truth). Bắt buộc ứng dụng kiểu dữ liệu `JSONB` cho các đối tượng linh động. Bảng `DocumentTypes` phải lưu trữ `form_schema` (khai báo các trường UI như: Short answer, Multiple choice, v.v.). Bảng `Documents` lưu trữ `form_data` (nội dung nộp thực tế) và `external_context` (Dữ liệu học vụ thu về).
- **Lập chỉ mục (Indexing):** Dữ liệu `JSONB` phải được gắn GIN Index để đảm bảo tốc độ Search Full-text dưới 300ms. Dữ liệu `status` và `current_dept_id` dùng B-Tree Index.
- **Lưu trữ Blob:** Mọi tài liệu (.jpg, .pdf) phải đẩy trực tiếp qua S3/MinIO Storage. Database chỉ lưu lại `file_url`, không lưu binary (Base64). Dung lượng max 5MB/file multipart.

---

## 3. Đặc tả Chức năng Kỹ thuật (Specific Requirements)

### 3.1 Nhóm Quản Trị Hệ Thống & Phân Quyền (SYS)
- **SYS-AUTH-01:** Hệ thống phân quyền 4 Role `[STUDENT, STAFF, APPROVER, ADMIN]`.
- **SYS-AUTH-02 (Security):** Mật khẩu mã hóa Bcrypt. JWT Auth yêu cầu sinh ra đủ 2 chìa `Access Token` (TTL: 1 hour) và `Refresh Token` (TTL: 7 days). Luồng gọi API nội bộ yêu cầu truyền Token ở Header `Authorization: Bearer`.
- **SYS-AUTH-03 (Department-Scoped RBAC - Core Rule):** Quy tắc Gắn phòng ban (Department Binding): User có Role `STAFF` và `APPROVER` BẮT BUỘC phải được cấu hình `dept_id`. Việc kiểm điểm soát quyền truy cập thực thi nghiêm ngặt: Nhân viên chỉ có thể Read/Write xử lý những hồ sơ (`Documents`) đang có `current_dept_id` trùng khớp hoàn toàn với `dept_id` của bản thân.
- **SYS-DEPT-01:** Phân cấp Cây Đơn Vị (Departments) bao gồm `OFFICE` (Các Phòng chức năng) và `FACULTY` (Các Khoa). Dữ liệu này được làm Khóa Ngoại (Foreign Key) định danh điểm đến trong quy trình xử lý. Đơn vị nào thì xem đơn đó.

### 3.2 Nhóm Trí tuệ Nhân tạo & Bóc tách (AI)
- **AI-OCR-01 (Pre-processing & Halt):** Tiến trình xử lý (Worker) thực hiện thuật toán OpenCV deskew. Nếu độ dài chuỗi ký tự trích xuất `len(ocr_raw_text) < 20`, hệ thống thực hiện cơ chế dừng sớm (early-exit/halt) để tối ưu hóa chi phí vận hành API, cập nhật trạng thái hồ sơ thành `INVALID_IMAGE_REJECTED`.
- **AI-CHECK-01 (Vision Check - MVP):** Sử dụng Model Vision kiểm định hình ảnh chứng từ học tập/y tế. Đổ Log "Missed Evidence" (vd: Thiếu tính mộc/chữ ký) cảnh báo đến System.
- **AI-CONTEXT-01 (Function Calling MVP):** Mô-đun LLM RAG bắt buộc có Tool calls để kích hoạt gọi REST API sang nhánh `/api/v1/integrations/mock/student-sis` nhằm dò tìm thông tin Nợ học phí, lịch vắng thi. Sau đó trộn vào Luồng lý luận (Reasoning) xuất ra Recommendation.
- **AI-ROUTE-01 (Routing):** Parse Output thông qua Pydantic JSON. Hệ thống nhìn vào mảng N-bước `workflow_steps` của loại đơn, và trỏ trạng thái về vạch xuất phát: Cập nhật `status = ROUTED_STEP_X`, `current_step_index = 0`. Nếu độ tin cậy `< 80%`, lùi về `PENDING_REVIEW_MANUAL`.

### 3.3 Nhóm Quy trình Đơn từ & SLA (Workflow - DOC)
- **DOC-WF-01:** Phương thức API cập nhật trạng thái hoạt động theo FSM (Finite State Machine). Các hành vi chuyển đổi: DRAFT -> PENDING_AI -> ROUTED_STEP_X <-> PROCESSING -> APPROVED_FINAL / REJECTED -> NEEDS_UPDATE.
- **DOC-WF-02 (SLA Watchdog):** Triển khai Scheduler (Cronjob) quét định kỳ mỗi 30 phút. Quét cột `created_at` và cấu hình `sla_hours`. Đạt mức cảnh nguy 1 (còn < 4 tiếng) -> Báo đỏ UI Staff. Đạt mức cảnh nguy 2 (quá hạn) -> Tự nhảy Email API.
- **DOC-WF-03 (Dynamic N-Step FSM Builder - MVP):** Giai đoạn MVP tập trung vào việc tự động hóa điều hướng hồ sơ (Task allocation). Quản trị viên (Admin) có thẩm quyền cấu hình chu trình luân chuyển trạng thái (Workflow cycle) thông qua mảng JSON `workflow_steps`. Khâu xét duyệt của chuyên viên tham gia vào quy trình đóng vai trò là các điểm kiểm soát (Checkpoints) của Máy trạng thái; khi thực hiện phê duyệt, hệ thống sẽ kiểm tra cấu hình mảng và điều hướng hồ sơ đến đơn vị thụ lý kế tiếp (Next Department) cho đến khi đạt trạng thái kết thúc `APPROVED_FINAL`. Kiến trúc hệ thống được thiết kế sẵn sàng cho việc tích hợp AI tự động hóa hoàn toàn (Future-Ready/AI-automated routing) trong các giai đoạn tiếp theo.
- **DOC-WF-04 (Dynamic Rejection Routing - FSM Engine):** Cơ chế điều hướng Động khi hồ sơ bị Từ chối. Trái ngược lại với luồng Cứng luôn hủy hồ sơ (TERMINAL_REJECT), Quản trị viên được phép cấu hình hành vi `on_reject` tại TỪNG bước trong luồng quy trình: 1) `RETURN_TO_STUDENT` - Trả lại cho sinh viên bổ sung (`NEEDS_UPDATE`), 2) `ROUTE_TO_STEP` - Chuyển ngược lại về một bước tuyến trước để duyệt lại (`ROUTED_STEP_X`), 3) `ROUTE_TO_DEPT` - Đẩy luồng về một Đơn vị đặc thù xử lý trường hợp lỗi, 4) `TERMINAL_REJECT` - Bác bỏ và đóng hồ sơ vĩnh viễn (`REJECTED`).
- **DOC-FORM-01 (Dynamic JSON Schema Validation):** Khi Sinh viên nộp một E-Form, Backend BẮT BUỘC phải đối chiếu payload JSON đầu vào (`form_data`) với cấu trúc `form_schema` của loại đơn tương ứng. Hệ thống phải thực thi Validation cực kỳ chặt chẽ ở cấp độ Backend: Các trường bắt buộc (Required), kiểu dữ liệu (String/Number/Array), độ dài giới hạn, và định dạng Regex (nếu cấu hình yêu cầu Email/Phone). Rejects với mã `422 Unprocessable Entity` nếu payload vi phạm.

---

## 4. Giao diện bên ngoài (External Interface Requirements)

### 4.1 Quy chuẩn Truyền tải Web (Client Endpoint)
- Giao diện xây dựng theo chuẩn PWA (Progressive Web App - Hỗ trợ offline caching cho Phase 2). Tính tương phản màu sắc đáp ứng Accessibilty WCAG 2.1.
- Giao diện Dashboard nội bộ (Staff) render kiểu Kanban (To-do, in progress, Done). Mọi HTTP request phải tuân thủ Asynchronous. Ví dụ: khi Student bấm Upload, Server trả ngay Code `202 Accepted` thay vì đợi AI OCR xử lý 10s xong mới báo (Tránh treo Thread máy chủ). Máy Client chịu trách nhiệm Polling tracking luồng đơn.

### 4.2 Chuẩn mực Xử lý Ngoại lệ API (Error Guidelines RFC 7807)
Mọi Exception bị Panic từ hệ thống Backend (File quá lớn, AI LLM Service bị ddos sập, Token hết hạn, hay tranh chấp dữ liệu) phải trả về cấu trúc chuẩn RFC 7807:

**Đặc tả mã lỗi 409 Conflict (Pessimistic Quota):**
Khi 2 Cán bộ bấm vào cùng 1 Đơn (API `/claim`), người bấm chậm hơn 1ms sẽ vấp vào cờ `locked_by_id`. Hệ thống chặn Transaction và ném lỗi 409 như sau:
```json
{
  "error_code": "RESOURCE_ALREADY_CLAIMED",
  "message": "Hồ sơ hiện đang được chuyên viên khác thụ lý. Vui lòng chọn hồ sơ khác để tránh xung đột dữ liệu.",
  "status_code": 409,
  "timestamp": "2026-04-09T..."
}
```

---

## 5. Đặc tính Dịch Vụ Cốt Lõi (Non-Functional Requirements)

| Đặc tính | Ràng buộc tiêu chuẩn (Constraint bounds) |
| :--- | :--- |
| **Recovery (DLQ)** | Job AI lỗi kết nối quá 3 lần phải bị chứa vào Dead Letter Queue (DLQ). Background Worker dùng Exponential Backoff (VD: Tenacity) tự Retry khi OpenAI quá tải (Rate limit 429). |
| **Transaction Logs**| Mọi lần chuyển đổi trạng thái đơn phải đi kèm thao tác Ghi chú thêm dòng ở bảng `Approvals` (Cột: `actor_id`, `action`, `comment`) sinh ra Audit Trail toàn diện. |
| **Data Hallucination** | Trường hợp LLM sinh ảo giác MSSV giả. Backend phải check chéo output `extracted_data.mssv` với Token JWT của Student. Nếu sai lệch -> Đánh Amber Alert nhãn hệ thống. |
| **Analytics (Phase 2)** | Cơ sở dữ liệu sẽ được Scale một cụm Node Read-Replica riêng dành cho AI Text-to-SQL ChatBot query thẳng không bị Block lệnh Insert gốc. |
| **Fraud Check (Phase 2)**| Agent chuyên xét duyệt EXIF file ảnh sinh viên gửi, tìm ELA (Error Level Analysis) nhằm bắt lỗi ghép File PDF/Photoshop tạo tài liệu giả, chống qua mặt nhà giáo dục. |

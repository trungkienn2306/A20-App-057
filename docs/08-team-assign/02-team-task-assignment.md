# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Phân công Nhiệm vụ Dự án (WBS - Module Based)

**Người lập:** AI Software Design Engineer
**Tiêu chuẩn:** Professional / Work Breakdown Structure
**Cấu trúc Đội ngũ:** 3 Thành viên (2 Kỹ sư Fullstack, 1 Kỹ sư AI)

---

## 1. Mục đích và Nguyên tắc Phân công

Tài liệu này quy định chi tiết cấu trúc phân rã công việc (WBS) cho dự án theo mô hình phân rã chức năng theo chiều dọc (Vertical Feature Slicing). Việc áp dụng mô hình này nhằm tăng cường tính độc lập tự chủ của từng kỹ sư thiết kế phần mềm, đồng thời hạn chế xung đột mã nguồn (Source Code Conflict) và sự phụ thuộc lẫn nhau giữa các thành phần hệ thống trong quá trình phát triển.

Phạm vi công việc chia thành 3 mảng chịu trách nhiệm (Ownership):
1. **Developer 1 (Fullstack Software):** Mảng thông tin định danh và Cổng giao tiếp phía sinh viên (Student & Core Identity).
2. **Developer 2 (Fullstack Software):** Mảng quản lý nội bộ, định tuyến và giao diện cho cán bộ/người phê duyệt (Staff & Workflow Routing).
3. **Developer 3 (AI Engineer):** Mảng xử lý dữ liệu nền, đường ống AI và chống giả mạo (AI Pipeline & Anti-Fraud).

Các công việc liên quan đến cơ sở hạ tầng chung (Thiết lập Docker Compose, CI/CD, thiết lập PostgreSQL) sẽ do Developer 1 và Developer 2 phối hợp triển khai ở cột mốc khởi động (Phase 0).

---

## 2. Giai đoạn 1: Triển khai MVP (Core Launch)

Các nhiệm vụ dưới đây chiếu theo các tính năng cốt lõi bắt buộc (Must-have / MVP) trong tài liệu PRD.

### 2.1 Developer 1 - Module "Cổng Sinh Viên & Hệ thống Lõi"
Chịu trách nhiệm thiết lập dữ liệu nền tảng và luồng đầu vào cho dữ liệu.

| Hạng mục cụ thể | Tham chiếu PRD | Bàn giao mong đợi (Deliverables) |
|---|---|---|
| **Cơ sở dữ liệu (Database)** | - | Thiết kế và khởi tạo bảng `users`. |
| **Bảo mật & Định danh (Auth)** | - | Xây dựng API `/v1/auth/login`, cấp phát Access/Refresh Token (JWT). Phân quyền Role-based Access Control (RBAC). |
| **Tiếp nhận luồng nộp hồ sơ** | F01 | Phát triển API `/v1/documents/upload` tiếp nhận dữ liệu số hóa (`multipart/form-data`). Tích hợp logic lưu trữ tệp tin trên AWS S3 / Minio. Khởi tạo bản ghi hồ sơ với trạng thái `PENDING_AI` và gửi thông điệp xử lý đến hàng đợi Redis Queue. |
| **Hệ thống E-Form** | F06 | Xây dựng màn hình nhập liệu đơn điện tử (thay cho ảnh chụp) cho sinh viên với các trường động phụ thuộc vào từng loại đơn (Conditional Logic). |
| **Giao diện Student Portal** | F07 | Viết Frontend Next.js màn hình phía sinh viên. Hiển thị danh sách các đơn đã nộp (gọi từ API). Màn hình theo dõi hành trình đơn (Stepper Timeline hiển thị real-time trạng thái đơn). |

### 2.2 Developer 2 - Module "Định Tuyến & Quản Trị Hệ Thống"
Chịu trách nhiệm hệ thống luân chuyển đơn, giao diện phê duyệt và xây dựng hạ tầng giả lập ngữ cảnh.

| Hạng mục cụ thể | Tham chiếu PRD | Bàn giao mong đợi (Deliverables) |
|---|---|---|
| **Cơ sở dữ liệu (Database)** | - | Thiết kế và khởi tạo bảng `departments`, `document_types`, `documents`, `approvals`. Khởi tạo cột `locked_by_id`, `locked_at`, `sla_deadline`. |
| **Hệ thống Mock API Gateway**| F12 | Viết các endpoints phụ trợ cấp `/v1/integrations/mock/*` (VD: `student-sis`). Giả lập trả về dữ liệu ngữ cảnh (nợ học phí, bảng điểm, vi phạm) làm môi trường cho nhánh AI phân tích chéo. |
| **Định tuyến N-Bước (Routing)**| F05 | Phát triển dịch vụ điều phối (Routing Engine) dựa trên kết quả trích xuất từ AI. Thiết lập điểm tiếp nhận ban đầu (`current_step_index = 0`) dựa trên cấu hình chu trình xử lý (`workflow_steps`) tại cơ sở dữ liệu. |
| **Admin Workflow Builder** | F11, F13 | Viết luồng CRUD API để Admin cấu hình linh hoạt N-bước xử lý của các Loại Đơn thay vì hardcode. Bật tắt cờ `ai_auto_route_capable`. |
| **Giao diện Staff Swimlanes**| F08, F09 | Phát triển giao diện quản trị phân tầng (Split-screen). Xây dựng bảng điều khiển (Dashboard) theo mô hình Swimlanes dựa trên phân loại hồ sơ và tích hợp chỉ số ưu tiên thời gian (SLA deadline sorting). Triển khai cơ chế chiếm quyền xử lý (Claim/Unclaim) nhằm ngăn ngừa xung đột truy cập đồng thời (phản hồi mã lỗi HTTP 409 Conflict). |

### 2.3 Developer 3 - Module "Bộ Não Điện Toán AI"
Chịu trách nhiệm nhận xử lý ảnh từ Background mà không can thiệp luồng User Request.

| Hạng mục cụ thể | Tham chiếu PRD | Bàn giao mong đợi (Deliverables) |
|---|---|---|
| **Hệ thống Background Worker** | N/A | Dựng Daemon Worker bằng Celery kết nối Redis. Hứng Job ID mỗi khi có đơn được nộp thành công. Cập nhật lại bản ghi vào DB sau chuỗi tác vụ. |
| **Cơ chế Tiền xử lý & OCR** | F02 | Triển khai các thuật toán xử lý hình ảnh: Giảm nhiễu (Denoising), hiệu chỉnh độ nghiêng (Deskewing). Tích hợp bộ thư viện Tesseract OCR để trích xuất văn bản thô (Plain Text) và lưu trữ tại thuộc tính `ocr_raw_text`. Tích hợp cơ chế dừng sớm (Early-exit/Halt) trong trường hợp dữ liệu đầu vào không hợp lệ. |
| **AI Classification** | F03 | Ứng dụng LLM/PhoBERT để gán mác `Document_Type_ID` dựa trên mô tả văn bản tìm được. |
| **Trích xuất Thực thể & Context** | F04, F12 | Sử dụng cấu trúc dữ liệu chuẩn hóa (Structured Output - Pydantic) phục vụ việc trích xuất MSSV, Họ tên. Triển khai cơ chế gọi hàm (Function Calling) nhằm thu thập dữ liệu ngữ cảnh (Contextual Data) phục vụ quá trình suy luận và đưa ra khuyến nghị xử lý. |
| **Evidence Check** | F04 | Cấu hình Agent Vision rà soát xem ảnh minh chứng có dấu tròn, chữ ký tươi hay không. Lên cờ (Flag) "Thiếu giấy xác nhận viện phí" nếu cần. |

---

## 3. Giai đoạn 2: Nâng Cấp và Mở Rộng (Future-Ready Phase)

Sau khi MVP ổn định tiến hành phân rã khối tính năng Nâng cao (Nice-to-have).

### 3.1 Developer 1 - Module "Tối Ưu Trải Nghiệm Sinh Viên"
- **Thiết lập Offline Mode (N06):** Nâng cấp mảng Frontend thành PWA (Progressive Web App). Cung cấp Service Worker cho phép sinh viên chụp ảnh không cần mạng, dữ liệu tự đẩy đi khi có LTE.
- **Push Notification & Email:** Xây dựng Cronjob Mail Server thông báo sự kiện (Gửi về Gmail khi bị Reject) hoặc cấu hình WebSocket / Firebase Cloud Messaging báo tin trực tiếp trên Portal.
- **Hệ thống Feedback (N07) & E-Signature (N04):** UI/UX đánh giá dịch vụ sau chứng thực. Logic tạo PDF trả về đi kèm chữ ký số hoá của Lãnh đạo nhà trường.

### 3.2 Developer 2 - Module "Tối Ưu SLA và Quản Trị"
- **SLA Watchdog Framework:** Thiết kế một Cronjob theo thời gian thực (ví dụ quét mỗi 30 phút). Tính toán `created_at` kết hợp với `sla_hours`. Đặt thuật toán gán "Cờ khẩn cấp đỏ" xuống UI Staff, tự động kích hoạt gửi Email Escalation cho Lãnh Đạo cấp khoa nếu nhân sự cấp dưới làm trễ đơn.
- **Template Form Builder (N05):** Giao diện phức tạp Drag & Drop giúp Admin tự lập các form mới mà Developer không cần can thiệp Codebase.
- **Bảng điều khiển Phân tích (Analytics Dashboard - N03):** Tích hợp thư viện trực quan hóa dữ liệu (Recharts) nhằm thống kê thời gian xử lý trung bình (AHT - Average Handling Time) và nhận diện các điểm nghẽn quy trình (Workflow Bottlenecks). Tối ưu hóa cơ sở dữ liệu thông qua cấu hình bản sao chỉ đọc (Read-Replica).

### 3.3 Developer 3 - Module "Phân Tích Dữ Liệu và Trí Tuệ"
- **AI Chatbot Text-to-SQL (N08):** Xây dựng LLM Agent (LangChain SQLDatabaseChain) nối trực tiếp Database Read-Replica của Developer 2. Viết Prompt giúp AI hiểu lược đồ cơ sở dữ liệu để dịch tiếng Việt tự nhiên thành SQL Query trả lời thông tin ngay lập tức (Ví dụ: "Còn bao nhiêu đơn khoa CNTT tồn đọng?"). 
- **Auto-Fraud Detection (N09):** Khởi tạo AI Model quét tính toàn vẹn của pixel file (Error Level Analysis - ELA) và kiểm tra metadata tiêu chuẩn EXIF để gắn cờ báo hiệu lừa đảo thay đổi điểm số/mã bệnh viện bằng Photoshop. 

---

## 4. Giao Thức Phối Hợp Mã Nguồn Định Danh (Collaboration Rules)

1. **API First Approach:** 
   - Trước thời điểm triển khai mã nguồn, Developer 1 và Developer 2 cần thống nhất đặc tả giao diện lập trình ứng dụng (API Specifications) và cấu hình dữ liệu mẫu (Mock Data). Phương pháp này cho phép các bên triển khai độc lập mà không phụ thuộc vào tiến độ của các mô-đun liên quan.
2. **Background Process Isolation:** 
   - Developer 3 (AI) thực hiện triển khai tại phân vùng `/ai-workers` hoàn toàn độc lập, cung cấp kết quả đầu ra trực tiếp vào cơ sở dữ liệu hoặc thông qua cơ chế Webhook. Phương pháp này giúp hạn chế tình trạng gia tăng kích thước và độ phức tạp của môi trường phụ thuộc (dependency bloat) tại máy chủ chính.
3. **Source Control:**
   - Hoạt động Git quy chuẩn. Developer phát triển theo các nhánh tính năng (Feature branches). Bắt buộc Pull Request được Code Review bởi thành viên còn lại (Software 1 review cho Software 2 và ngược lại) trước khi sáp nhập vào Main branch. Mọi thay đổi về cấu trúc Database Schema đều phải thống qua Alembic Migrations chung.

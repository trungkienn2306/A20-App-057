# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Bảng Phân Công Nhiệm Vụ Theo Đặc Tả SRS (SRS Module Assignment)

**Người lập:** AI Software Design Engineer
**Định dạng:** Matrix Assignment (ISO/IEC IEEE 29148 Traceability)

---

## 1. Mục Đích Tài Liệu

Tài liệu này đóng vai trò bản đồ thực thi (Traceability Matrix) cho các kỹ sư phần mềm. Dựa trên Bảng phân chia việc theo Module và Tài liệu Đặc tả Yêu cầu Hệ thống (SRS), luồng công việc sẽ được phân rã thành các gói mã nguồn cụ thể tương ứng với từng thành viên nhằm đáp ứng chính xác các yêu cầu kỹ thuật: SYS-AUTH, SYS-DEPT, AI-OCR, AI-ROUTE, DOC-WF…

Cấu trúc nhân sự triển khai:
- **Developer 1 (Fullstack Software):** Mảng Cổng thông tin Sinh Viên & Hệ thống lõi định danh nội bộ.
- **Developer 2 (Fullstack Software):** Mảng Cổng thông tin Quản Trị & Hệ thống định tuyến logic.
- **Developer 3 (AI Engineer):** Mảng Data Pipeline ảo hóa & Mô hình AI.

---

## 2. Giao Việc Dựa Trên Đặc Tả Chức Năng (Specific Requirements Mapping)

### 2.1 Mảng Quản Trị Hệ Thống & Phân Quyền (SYS Layer)

| Mã SRS | Yêu cầu Kỹ thuật chi tiết | Phân công (Assignee) | Bàn giao mã nguồn (Code Delivery) |
| :--- | :--- | :--- | :--- |
| **SYS-AUTH-01** | Hỗ trợ phân quyền đa vai trò (Student, Staff, Approver, Admin). | **Developer 1** (Fullstack) | - Backend: Khởi tạo mô-đun định danh `auth` (FastAPI), thiết lập cơ chế xác thực JWT và Middleware kiểm soát truy cập. <br>- Frontend: Phát triển giao diện đăng nhập (Login/SSO) và cơ chế quản lý phiên (Session/Token management). |
| **SYS-DEPT-01 / DOC-WF-03** | Vận hành module quản lý CRUD các Phòng ban và DocumentTypes. Cấu hình mảng JSONB N-bước. | **Developer 2** (Fullstack) | - Backend: Xây dựng REST API nhanh `/admin/departments` và `/admin/document-types/{id}/workflow`. <br>- Frontend: Giao diện Configuration Builder kéo thả Workflow động cho Admin quản trị. |

### 2.2 Mảng Xử Lý Trí Tuệ Nhân Tạo & Bóc Tách (AI Layer)

| Mã SRS | Yêu cầu Kỹ thuật chi tiết | Phân công (Assignee) | Bàn giao mã nguồn (Code Delivery) |
| :--- | :--- | :--- | :--- |
| **AI-OCR-01** | Trích xuất tiếng Việt có dấu. Đúc khuôn cấu trúc và phản hồi JSON (Tên, MSSV, Lý Do). | **Developer 3** (AI Eng) | Thiết lập Celery Worker xử lý nền độc lập. Cấu hình module Tesseract/Vision và bộ System Prompt cho LLM xuất format Pydantic. |
| **AI-CHECK-01** | Quét minh chứng đính kèm (giấy khám sức khỏe) kiểm tra tính thiếu/đủ của thông tin (Mộc, chữ ký). | **Developer 3** (AI Eng) | Tích hợp Vision LLM chạy rà quét xác thực ảnh đính kèm. Lập trình cấu trúc cảnh báo "Missed Evidence". |
| **AI-CONTEXT-01** | Kết nối qua Mock API Gateway thu thập ngữ cảnh tài khoản người dùng phục vụ mồi lý luận. | **Phối hợp Dev 2 & Dev 3** | - Dev 2: Code `Mock API Gateway` nhả dữ liệu học phí JSON. <br>- Dev 3: Lập trình cơ chế LLM Function Calling tự chủ động fetch API của Dev 2 để nạp Data. |
| **AI-ROUTE-01** | Khởi tạo trạng thái hồ sơ tại điểm tiếp nhận định danh (`ROUTED_STEP_X`, `step_index=0`). Duy trì thuộc tính `ai_auto_route_capable` phục vụ giai đoạn mở rộng (Phase 2). | **Developer 2** (Fullstack) | Backend Core: Phát triển dịch vụ điều phối dữ liệu (Routing Engine). Tiếp nhận dữ liệu trích xuất từ AI Worker và thực hiện luân chuyển hồ sơ đến đơn vị thụ lý chuyên môn đầu tiên (Workflow initialization). |

### 2.3 Mảng Giao Diện Cổng & Quy Trình Định Tuyến (Workflow Layer)

| Mã SRS | Yêu cầu Kỹ thuật chi tiết | Phân công (Assignee) | Bàn giao mã nguồn (Code Delivery) |
| :--- | :--- | :--- | :--- |
| **DOC-WF-01** | Cấu trúc chu trình trạng thái dựa trên máy trạng thái hữu hạn (FSM): DRAFT -> PENDING_AI -> ROUTED_STEP_X -> PROCESSING_CLAIMED -> APPROVED_FINAL. | **Developer 2** (Fullstack) | Xây dựng bộ API xử lý nghiệp vụ phê duyệt hồ sơ. Tích hợp cơ chế chiếm quyền xử lý (Claim/Unclaim) và phản hồi mã lỗi `HTTP 409 Conflict` nhằm ngăn ngừa xung đột truy cập đồng thời (concurrency conflict). Thiết kế giao diện quản trị dạng Swimlanes hỗ trợ sắp xếp ưu tiên theo thời gian xử lý (SLA-based sorting). |
| **DOC-WF-02** | Luồng nghiệp vụ "Yêu cầu hiệu đính" (Needs Update) nhằm tiếp nhận tài liệu/minh chứng bổ sung từ người dùng. | **Phối hợp Dev 1 & Dev 2** | - Dev 2: Phát triển các điểm cuối (Endpoints) yêu cầu bổ sung thông tin và ghi nhận phản hồi. <br>- Dev 1: Phát triển giao diện tương tác phía người dùng, hỗ trợ tính năng cập nhật hồ sơ trực tiếp trên thực thể hiện hữu. |
| **UI-PORTAL-01** | Giao diện cổng thông tin đảm bảo tiêu chuẩn tương phản (Accessibility) và tối ưu hóa cho thiết bị di động (Mobile-First responsive). | **Developer 1** (Fullstack) | Frontend: Ứng dụng thư viện thiết kế quy chuẩn (Tailwind CSS, Radix UI). Căn chỉnh bố cục tương thích đa thiết bị (Responsive design). |

### 2.4 Phi Chức Năng & Kết Nối Ngoại Vi (Non-Functional Layer)

| Yêu cầu hiệu năng | Ràng buộc tiêu chuẩn (Constraint Bounds) | Phân công (Assignee) | Bàn giao mã nguồn (Code Delivery) |
| :--- | :--- | :--- | :--- |
| **Giao tiếp Dị bộ** | API phản hồi < 300ms. Luồng xử lý nặng hình ảnh >10s phải đẩy trọn vẹn xuống Async Queue. | **Developer 1 & 2** | Cấu hình Message Broker Queue. Developer 1 xây dựng cơ chế Polling (hoặc SSE/WebSocket) trên Next.js chờ phản hồi Background. |
| **Email Service** | Tích hợp SMTP gửi thông báo khẩn ngay khi thay đổi quy trình. | **Developer 2** (Fullstack) | Lập trình các hàm Background Task phụ trợ nội bộ trong tầng FastAPI để gửi Mail sự kiện `APPROVED` / `REJECTED`. |
| **An toàn Hệ thống** | Thiết lập cơ chế xử lý lỗi quá hạn yêu cầu (Timeout Exception Handling) và phòng ngừa rủi ro hệ thống. | **Developer 3** (AI Eng) | Triển khai thuật toán Exponential Backoff (Mô-đun Tenacity) nhằm thực hiện cơ chế tự động thử lại (Retry) khi các dịch vụ AI bên thứ ba gặp sự cố quá tải, nâng cao tính ổn định của hệ thống (System Resilience). |

---

## 3. Khuyến Nghị Phối Hợp Mã Nguồn (Version Control Constraints)

Để đảm bảo quy trình quản trị nhóm kỹ thuật 3 thành viên hoạt động trơn tru:
1. **Developer 1 (Student Module Layer)**: Nắm mã nguồn chính ở khối `apps/frontend/student-portal` và khối lõi phiên `apps/backend/auth`.
2. **Developer 2 (Workflow Module Layer)**: Nắm mã nguồn chính ở khối `apps/frontend/staff-dashboard` và hệ thống xử lý trung tâm `apps/backend/workflow`.
3. **Developer 3 (AI Module Layer)**: Hoạt động biệt lập ở khối tác vụ ngoài `apps/ai-worker/`.

Ở thời điểm khởi tạo dự án đầu tiên (Phase 0), nhiệm vụ cấu trúc tệp hợp nhất `docker-compose.yml` khởi chạy Container hạ tầng bắt buộc do Developer 1 và Developer 2 phối hợp tạo lập để đảm bảo môi trường phát triển (Local Test Integration) chung cho cả 3 thành viên không bị sai lệch thư viện.

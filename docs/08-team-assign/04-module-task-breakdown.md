# Bảng Phân Rã Nhiệm Vụ THEO CẤU TRÚC MODULE (Module-Based Task Breakdown)

**Mục tiêu:** Nhằm hỗ trợ quản lý Repository mã nguồn dựa trên phân tầng Module (Kiến trúc Monorepo hoặc Micro-services). Dưới đây là bảng chia nhỏ công việc (Work Breakdown Structure) được gom nhóm lại tương ứng với các Module/Thư mục phát triển độc lập trong dự án.

---

## 1. Module Lõi Máy Chủ: `apps/backend/core-api`
*Chức năng: Nhận diện người dùng, điều phối phân tầng dữ liệu nền tảng và cung cấp REST APIs.*

- **Sub-module Identity & Auth (Xác thực và Danh tính) - [Developer 1]:**
  - Tích hợp Middleware FastApi/JWT kiểm soát phân quyền (Role-Based Access Control).
  - Phụ trách Endpoint đăng nhập (Login/SSO) và chống tấn công Brute-Force bằng Redis block list.
- **Sub-module Master Data (Quản trị Hệ thống gốc) - [Developer 2]:**
  - CRUD API Khởi tạo danh mục Phòng ban/Khoa (`/api/admin/departments`).
  - CRUD API Quản trị Loại biểu mẫu hành chính (`/api/admin/document-types`).
  - Cấu hình API thiết lập ma trận JSON Định tuyến N-Bậc (`workflow_steps`).
- **Sub-module E-Document Upload - [Developer 1]:**
  - Logic nhận phân luồng File tải lên (Upload Endpoint) với kích thước và định dạng nghiêm ngặt. Phân vùng đẩy bản ghi lên S3 Storage.

---

## 2. Module Máy Trạng Thái Định Tuyến: `apps/backend/workflow-engine`
*Chức năng: Thành phần cốt lõi quản lý logic luân chuyển hồ sơ tự động (Core Workflow Engine).*

- **Sub-module FSM Routing (Định tuyến thông minh) - [Developer 2]:**
  - Thiết lập khối tính toán thay đổi chỉ số vòng lặp `current_step_index`.
  - Điều hướng và gán nhãn `current_dept_id` kế tiếp dựa trên đánh giá danh sách cấu hình động.
- **Sub-module Concurrency Lock (Xử lý Tranh chấp Hồ sơ) - [Developer 2]:**
  - Lập trình Endpoint tiếp nhận tác vụ Gán / Hủy quyền thụ lý (`Claim/Unclaim API`).
  - Triển khai kịch bản Postgres Transaction `.with_for_update()` nhằm kiểm soát truy cập đồng thời.
  - Phản hồi mã lỗi `HTTP 409 Conflict` trong trường hợp phát sinh tranh chấp dữ liệu.
- **Sub-module Timeline Aggregation (Tính toán Thời lượng SLA) - [Developer 2]:**
  - Phụ trách luồng Service tính cấu hình độ trễ dự kiến từ `created_at` kết hợp thuộc tính giờ định mức của văn bản. Khởi tạo mảng xếp hạng ưu tiên thời gian trả về UI nhân viên.

---

## 3. Module Tiến Trình Di Bộ: `apps/workers/ai-pipeline`
*Chức năng: Hoạt động song song đằng sau hệ thống. Chịu trách nhiệm bóc tách ngôn ngữ và nhận dạng ký tự.*

- **Sub-module OCR Processing (Trích xuất văn bản quang học) - [Developer 3]:**
  - Tiếp nhận Message Broker từ Redis Queue. Xử lý thuật toán căn chiểu hình ảnh (Deskew) và OpenCV mảng ma trận xám. Nạp thư viện Tesseract.
  - Phủ quyết ngắt sớm (Trigger halt) khi dữ liệu chuỗi không đủ độ chính xác. Báo cáo Database mã hủy khởi tạo.
- **Sub-module Semantic Extraction (Ngữ nghĩa & Bóc tách LLM) - [Phối hợp Dev 2 & Dev 3]:**
  - Gọi Request đến LLM Gateway (Theo khuôn mẫu Prompt định sẵn).
  - Yêu cầu cấu trúc xuất JSON Schema Strict.
- **Sub-module Data Validation & Routing Flag - [Developer 3]:**
  - So khớp mã định danh sinh viên (ID) trên ảnh chụp đối chiếu qua Token ID tài khoản để chống nguy cơ nhận nhầm dạng do ảo giác hệ thống (AI Hallucination).

---

## 4. Module Giao Diện Người Dùng: `apps/frontend/student-portal`
*Chức năng: App PWA Mobile-First dành cho Sinh viên khai báo hồ sơ.*

- **Sub-module Upload Interface - [Developer 1]:**
  - Dựng giao diện form khai báo động hiển thị điều hướng trường thông tin (Dynamic Forms) chiếu theo loại đơn chọn sẵn.
  - Gắn hệ thống quét Camera và chọn Tệp tin.
- **Sub-module Document Tracking (Định vị tiến trình) - [Developer 1]:**
  - Phát triển giao diện chuỗi thanh dọc (Vertical Timeline Stepper) báo cáo các trạm xử lý.
  - Ứng dụng kỹ thuật UI Polling Data để tự làm mới lộ trình phê duyệt không yêu cầu nhấn Refresh.

---

## 5. Module Bảng Điều Khiển Cán Bộ: `apps/frontend/staff-dashboard`
*Chức năng: Màn hình nội bộ tốc độ cao hỗ trợ Nhân sự kiểm tra lỗi.*

- **Sub-module Queue Swimlanes (Kênh chờ phân loại) - [Developer 2]:**
  - Dựng bộ khung UX/UI dạng Accordion. Lên định dạng màu nền cảnh báo giới hạn độ trễ SLA (SLA Watchdog).
  - Tích hợp kỹ thuật khóa Vô hiệu Nút Nhấn (Button Disable & CSS Grayscale) nếu phát hiện đơn đang bị Cán bộ khác tiếp quản.
- **Sub-module Split-Screen Review (Giao diện Phê duyệt Song song) - [Developer 2]:**
  - Lập trình bố cục chia đôi (Split Pane): Hiển thị hồ sơ số hóa và các trường dữ liệu hiệu đính.
  - Tối ưu hóa phím tắt hệ thống (Keyboard Accessibility) qua phím Tab và Enter để nâng cao hiệu suất phê duyệt. Kích hoạt cảnh báo trực quan (Highlight red flags) tại các trường dữ liệu có chỉ số tin cậy thấp từ AI.

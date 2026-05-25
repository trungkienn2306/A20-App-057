# Bảng Phân Công Nhiệm Vụ Theo Giao Diện (Screen-Based Task Assignment)

**Mục tiêu:** Cung cấp góc nhìn phân chia công việc dựa trên các Màn hình (UI Screens) trực quan mà người dùng sẽ tương tác, thay vì chia theo module backend hay kiến trúc hệ thống. Tài liệu này giúp đội ngũ Frontend tập trung phát triển và khớp nối luồng thao tác (User Flow) theo từng phân quyền (Role) cụ thể.

---

## 1. Giao diện Cổng Sinh Viên (Student Portal)
👤 **Đối tượng sử dụng (Role):** `STUDENT`
👨‍💻 **Phân công (Assignee):** **Developer 1 (Fullstack)**

Đây là phân hệ thiết kế ưu tiên tối ưu hóa cho thiết bị di động (Mobile-First / PWA). Sinh viên thao tác hoàn toàn thông qua giao diện này.

| Mã Màn Hình | Tên Màn Hình (Screen Name) | Chức năng & Yêu cầu Kỹ thuật (Technical Specs) |
|---|---|---|
| **SCR-STU-01** | **Màn hình Đăng nhập (Student Login)** | - Form xác thực User/Password cơ bản gắn kèm cờ `role=STUDENT`.<br>- Hiển thị cảnh báo lỗi (Brute-force) nếu sai mật khẩu nhiều lần. |
| **SCR-STU-02** | **Trang chủ & Lịch sử Hồ sơ (Dashboard)** | - Hiển thị danh sách các hồ sơ Sinh viên đã nộp.<br>- Tùy chọn lọc trạng thái (Đang chờ, Đã duyệt, Bị từ chối).<br>- Tích hợp khung Skeleton Loading trong lúc chờ Backend API. |
| **SCR-STU-03** | **Màn hình Nộp Đơn (Upload Form)** | - Dropdown chọn loại biểu mẫu hành chính.<br>- Khu vực Drag & Drop tải tệp tin PDF/Ảnh.<br>- Validate phía Client: Dung lượng `< 10MB`, đúng định dạng. |
| **SCR-STU-04** | **Chi tiết Hành trình Đơn (Progress Tracker)** | - Màn hình chứa Stepper Tracker xổ dọc báo cáo vị trí hồ sơ.<br>- Liên kết cơ chế tự động làm mới `Data Polling` mỗi 15s để xem tiến trình Worker AI bóc tách ở hậu cảnh. |

---

## 2. Giao diện Cán Bộ Xử Lý (Staff / Approver Dashboard)
👤 **Đối tượng sử dụng (Role):** `STAFF`, `APPROVER` (Cán bộ Y tế, Giáo vụ Khoa, Ban Tài chính...)
👨‍💻 **Phân công (Assignee):** **Developer 2 (Fullstack)**
🤖 *Hỗ trợ API/Model Data:* **Developer 3 (AI Eng)**

Đây là màn hình năng suất cao (High-productivity Dashboard) dành cho máy tính (Desktop-Only), hỗ trợ cán bộ xử lý hàng ngàn chứng từ mỗi ngày.

| Mã Màn Hình | Tên Màn Hình (Screen Name) | Chức năng & Yêu cầu Kỹ thuật (Technical Specs) |
|---|---|---|
| **SCR-STF-01** | **Bảng Kênh Chờ Phân Loại (Swimlane Dashboard)** | - Hiển thị danh sách hồ sơ cần xử lý chia thành các Accordion (hộp sổ dọc) theo `Loại Đơn`.<br>- **UI SLA Highlight:** Đổi màu nền đỏ/vàng cho các đơn quá hạn SLA.<br>- Hiển thị Label báo hiệu "Đơn đang bị khóa bởi Cán bộ X" (vô hiệu hóa nút thao tác nếu trúng HTTP 409). |
| **SCR-STF-02** | **Màn hình Phê chuẩn Phân đôi (Split-Screen Review)** | - **Cột Trái:** `PDF/Image Viewer` cho phép phóng to, thu nhỏ ảnh gốc.<br>- **Cột Phải:** `Form Dữ Liệu` (Đã được OCR và LLM điền sẵn).<br>- **UI AI Highlight:** Các trường dữ liệu AI nghi ngờ (Confidence thấp) phải được tô viền đỏ (Highlight Red Flags).<br>- Hỗ trợ phím tắt (`Tab`, `Enter`) để duyệt nhanh không cần chuột. |
| **SCR-STF-03** | **Popup Viết Nhận Xét (Reject / Clarify Dialog)** | - Modal xuất hiện khi cán bộ từ chối hoặc yêu cầu bổ sung.<br>- Form điền lý do chi tiết để trả ngược về cho sinh viên (Routing lùi tiến trình). |

---

## 3. Giao diện Quản Trị Hệ Thống (Admin Dashboard)
👤 **Đối tượng sử dụng (Role):** `ADMIN` (Ban Quản Trị Hệ Thống, Trưởng phòng IT)
👨‍💻 **Phân công (Assignee):** **Developer 2 (Fullstack)**

Màn hình cấu hình luồng định tuyến (Workflow Builder) và thiết lập danh mục nền tảng (Master Data). Chú trọng vào tính hệ thống thay vì trải nghiệm tương tác liên tục.

| Mã Màn Hình | Tên Màn Hình (Screen Name) | Chức năng & Yêu cầu Kỹ thuật (Technical Specs) |
|---|---|---|
| **SCR-ADM-01** | **Quản lý Danh mục (Master Data CRUD)** | - Giao diện Data Table liệt kê và thêm mới `Phòng Ban/Khoa` (Departments).<br>- Quản trị người dùng hệ thống (Tạo tài khoản STAFF, gán phòng ban). |
| **SCR-ADM-02** | **Quản lý Loại Biểu Mẫu (Document Types Config)** | - Bảng danh mục biểu mẫu hành chính (Đơn xin nghỉ ốm, Miễn giảm học phí...).<br>- Lập trình giao diện thêm mới (Create Form) cấu hình SLA mặc định cho từng loại. |
| **SCR-ADM-03** | **Khởi tạo Luồng Duyệt Động (Workflow Builder)** | - Màn hình UI phức tạp cho phép định nghĩa mảng JSON `workflow_steps`.<br>- Chức năng thêm/bớt Step (Ví dụ: Bước 1 -> Y tế, Bước 2 -> Khoa).<br>- Checkbox tính năng linh hoạt: Bật cờ `Tự động Duyệt AI` cho từng bước cụ thể (Chuẩn bị cho Phase 2). |

---

## 💡 Tổng Kết Phân Công Nhanh (Cheat Sheet)

*   **Developer 1:** `SCR-STU-01` -> `SCR-STU-04` (Toàn bộ Giao diện Di động Sinh Viên).
*   **Developer 2:** `SCR-STF-01` -> `SCR-STF-03` (Hệ thống Xử lý Công văn Khối văn phòng) và `SCR-ADM-01` -> `SCR-ADM-03` (Bảng Quản trị Hệ thống).
*   **Developer 3:** Phối hợp cùng Developer 2 tại màn hình `SCR-STF-02` để đẩy luồng dữ liệu chuẩn (Confidence Score) qua REST API lên bảng Form.

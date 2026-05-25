# Bảng Phân Công Nhiệm Vụ & Phân Rã Chức Năng (MVP Task Breakdown - Phase 1)

**Mục tiêu:** Liệt kê toàn bộ các phân hệ cốt lõi (Core Modules) dựa trên tài liệu Đặc tả Yêu cầu Hệ thống (SRS) và Đặc tả Sản phẩm (PRD). Tài liệu này nhằm định hướng cho đội ngũ kỹ sư phát triển phiên bản MVP (Human-in-the-loop) với khả năng quản lý dữ liệu toàn vẹn và các tiêu chuẩn kiểm soát lỗi (Validation Framework) nghiêm ngặt.

---

## 1. Phân hệ Cơ Sở Dữ Liệu & Nền Tảng (Backend Core Infrastructure)
**Mục tiêu:** Xây dựng hạ tầng cơ sở dữ liệu PostgreSQL, cấu trúc Object-Relational Mapping (ORM) và cơ chế phân quyền bảo mật cấp ứng dụng.

| ID | Nhiệm Vụ Chi Tiết | Đặc Tả Logic & Tiêu Chuẩn Kiểm duyệt (Strict Validations) | Phân công (Assignee) | Mức độ |
|---|---|---|---|---|
| **T1.1** | **Thiết lập Docker & Khởi tạo CSDL** | - Sử dụng `docker-compose.yml` tích hợp PostgreSQL 15 và Redis 7.<br>- Tích hợp thư viện SQLModel làm cấu trúc ORM. Ánh xạ toàn bộ 5 thực thể chính. Cột `extracted_data` bắt buộc sử dụng định dạng `Column(JSON)` đồng thời tạo lược đồ GIN Index trên PostgreSQL nhằm tối ưu truy vấn Full-text. | **Phối hợp Dev 1 & Dev 2** | Rất Cao |
| **T1.2** | **Phân hệ Xác Thực (Authentication)** | - Mã hóa mật khẩu người dùng thông qua thuật toán `Bcrypt` với cơ chế Random Salt (Độ phức tạp 12 vòng).<br>- Token JWT đính kèm Access Token (1 giờ) và Refresh Token (7 ngày). Payload chứa: `{id, role, dept_id}`.<br>- **Edge Case:** Thiết lập cơ chế chống Tấn công dò rỉ mật khẩu (Brute-force). Nếu thất bại 5 lần, lưu trữ thông tin ở Redis và từ chối mọi yêu cầu từ IP đó trong 15 phút. | **Developer 1** (Fullstack) | Cao |
| **T1.3** | **Middleware Quản trị Quyền Truy cập (RBAC)**| - Thiết lập Dependency Injection trong FastAPI (`Depends()`) để kiểm soát các tuyến Endpoint:<br> + Tuyến `/api/admin/*` -> Chỉ quyền `ADMIN`.<br> + Tuyến `/api/staff/*` -> Quyền `STAFF` hoặc `APPROVER`.<br> + Tuyến `/api/student/*` -> **Ngăn chặn lỗ hổng IDOR:** Middleware có nghĩa vụ kiểm tra Token ID phải trùng khớp tuyệt đối với định danh UUID truy vấn. Trả về mã lỗi `HTTP 403 Forbidden` đối với các truy cập bất hợp lệ chéo tài khoản. | **Developer 1** (Fullstack) | Cao |
| **T1.4** | **Phân hệ Quản trị Dữ liệu Gốc (Master Data)** | - Cung cấp API thay đổi CRUD Phòng ban và Tên gọi Biểu mẫu.<br>- Đối với cấu hình Đơn: Ghi nhận Mảng JSON `workflow_steps` quy định vòng đời luân chuyển. Áp dụng Pydantic Model để Validation: Mảng luân chuyển không được rỗng, chạy vòng lặp xác minh toàn bộ `dept_id` tồn tại trong hệ thống (Tránh tình trạng đơn từ thiếu đích đến). | **Developer 2** (Fullstack) | Trung |

---

## 2. Phân hệ Máy Trạng Thái Định Tuyến (FSM Approval Engine)
**Mục tiêu:** Điều hướng luồng chu trình công việc tự động (Workflow) và kiểm soát tính toàn vẹn phiên làm việc, ngăn ngừa hiện tượng tranh chấp nguồn lực xử lý.

| ID | Nhiệm Vụ Chi Tiết | Đặc Tả Logic & Tiêu Chuẩn Kiểm duyệt (Strict Validations) | Phân công (Assignee) | Mức độ |
|---|---|---|---|---|
| **T2.1** | **Giao thức Upload Đơn (Async Response)** | - API tiếp nhận dữ liệu Multipart Form. Kiểm tra giới hạn dung lượng File (< 10MB).<br>- Phân loại định dạng tệp thông qua Regex: Chấp nhận `pdf, jpeg, png, jpg`. Kích hoạt lỗi HTTP 415 đối với các định dạng không hỗ trợ.<br>- Lưu trữ lên hệ thống Object Storage (S3). Khởi tạo bản ghi tại PostgreSQL (`status=PENDING_AI`) và đẩy mã ID xuống Redis Queue. Cung cấp API Response mã `HTTP 202 Accepted` cho phép chuyển giao diện sang màn hình đợi ngầm. | **Developer 1** (Fullstack) | Cao |
| **T2.2** | **Cơ chế Khóa Tranh Chấp (Pessimistic DB Lock)** | - API `POST /{id}/claim` cho phép Cán bộ phân bổ đơn về tài khoản.<br>- **Kiến trúc:** Triển khai truy vấn SQL khóa dòng `FOR UPDATE`. Lấy bản ghi đánh giá thuộc tính `locked_by_id`.<br>- **Validation:** NẾU thuộc tính `locked_by_id` không mang giá trị NULL, API trả về chỉ thị lỗi `HTTP 409 Conflict: Resource đã có người thụ lý`. NGƯỢC LẠI: Hệ thống ghi nhận UUID của Cán Bộ hiện hành vào tham số `locked_by_id` và lưu giữ mốc thời gian `locked_at`. | **Developer 2** (Fullstack) | Rất Cao |
| **T2.3** | **Cơ chế Đẩy Trạng Thái (FSM Next-Step)** | - Ghi nhận sự kiện Cán bộ Xác nhận hoàn tất bước duyệt. Thuật toán hoạt động:<br> + Tính toán tham số `current_step_index`. Thực hiện toán tử tăng bước (+1).<br>- **Ngữ cảnh 1:** Nếu Index + 1 vẫn nhỏ hơn tổng chiều dài chuỗi `workflow_steps`. Backend cập nhật tham số `current_dept_id` thành UUID Phòng ban tiếp theo. Giải phóng biến khóa `locked_by_id`. Chuyển đổi trạng thái đơn sang `ROUTED_STEP_X`.<br>- **Ngữ cảnh 2:** Nếu Index + 1 bằng cấu hình biên (Hết danh sách). Tuyên bố hoàn tất và cấp trạng thái cuối `APPROVED_FINAL`. | **Developer 2** (Fullstack) | Rất Cao |
| **T2.4** | **Phản Hồi Tiến Trình Thời Gian Thực (Tracking)** | - API `GET /{id}` dành cho Sinh viên.<br>- Bổ sung khối đối tượng `workflow_progress` (Chứa đựng Bước hiện tại, Tổng số bước, Tên văn phòng lưu trữ hồ sơ). Dữ liệu này cung cấp để Frontend dựng thanh định vị hành trình văn bản. | **Developer 1** (Fullstack) | Cao |
| **T2.5** | **Gom Nhóm & Tính Toán Độ Trễ (Group & SLA)** | - API `GET /documents` dành cho chuyên viên. Khởi tạo truy vấn B-Tree qua tập `(dept_id, status, sla_deadline)` tại bảng `documents`.<br>- Hệ thống cung cấp chuỗi kết quả được phân nhóm (Grouping) theo loại biểu mẫu hồ sơ.<br>- Giao thức Sắp xếp: Yêu cầu áp dụng OrderBy trên trường `sla_deadline` tăng dần, hiển thị hồ sơ quá hạn hoặc ưu tiên cao lên vị trí dẫn đầu hàng đợi. | **Developer 2** (Fullstack) | Trung bình |

---

## 3. Phân hệ Thị giác máy tính xử lý bất đồng bộ (Asynchronous Computer Vision)
**Mục tiêu:** Áp dụng hệ thống Worker phân mảnh theo chiều dọc, bảo vệ API luồng phản hồi trực tiếp. Nghiêm cấm ảnh hưởng Thread Pooling.

| ID | Nhiệm Vụ Chi Tiết | Đặc Tả Logic & Tiêu Chuẩn Kiểm duyệt (Strict Validations) | Phân công (Assignee) | Mức độ |
|---|---|---|---|---|
| **T3.1** | **Ngắt Sớm Thuật Toán Khung Ảnh (Engine Halt)** | - Tiến trình Tesseract trả về tài liệu dạng thô (Raw text).<br>- **Validation Optimizer:** Thiết lập điều kiện `if length(raw_text.strip()) < 20` chuỗi ký tự. Hệ thống hủy thao tác Call Mô hình Trí tuệ AI, cập nhật dữ liệu báo lỗi thẳng `INVALID_IMAGE_REJECTED` chuyển qua phương thức Cảnh báo phía giao diện người dùng. Mục đích: Loại trừ ảnh rác, nhiễu và bảo vệ tài nguyên chi phí Token của LLM Provider. | **Developer 3** (AI Eng) | Cao |
| **T3.2** | **Hệ Phân Tích Ngữ Cảnh Tri thức mở rộng (RAG Context)** | - Thực hiện truy xuất API đến SIS Gateway nhằm tải dữ liệu ngữ cảnh sinh viên (Danh mục điểm, Lịch sử kỷ luật).<br>- Pydantic Output Validation: Yêu cầu Mô hình LLM phân tích định dạng output đạt chuẩn Schema ấn định. Xuất thuộc tính đối tượng `(confidence, entities{}, recommend...)` để quy hoach chuẩn chỉ định hướng Database. | **Phối hợp Dev 2 & Dev 3** | Cao |
| **T3.3** | **Cơ Chế Phủ Quyết Ảo Giác Thuật Toán (Anti-Hallucination Default)** | - Quá trình Pydantic Map xuất dữ liệu ra hệ thống.<br>- **Validation Cấp Hệ Thống:** Triệu gọi thuật toán kiểm chéo (Cross-verify). NẾU chuỗi tên/MSSV trích xuất từ văn bản khác biệt đáng kể với token định danh upload của user gốc.<br>- **Thực thi:** Trấn áp ngưỡng tỷ lệ Tự Tin (`confidence = 0`). Kích hoạt cờ yêu cầu sự nhập cuộc đánh giá của Ban rà soát (Manual Staff Data correction). | **Developer 3** (AI Eng) | Rất Cao |

---

## 4. Phân hệ Trải Nghiệm Giao Diện Người Dùng (Frontend UI/UX)
**Mục tiêu:** Tối ưu hóa chu trình thao tác. Loại bỏ độ ngắt quãng hiển thị và tăng tính trực quan.

| ID | Nhiệm Vụ Chi Tiết | Đặc Tả Logic & Tiêu Chuẩn Kiểm duyệt (Strict Validations) | Phân công (Assignee) | Mức độ |
|---|---|---|---|---|
| **T4.1** | **Không Gian Dashboard Phân Hạng (Swimlane UI)** | - Kết xuất API List và triển khai giao diện thành các khoang nội dung (Accordion) sổ dọc theo từng phân lớp Văn Bản.<br>- Tích hợp nhãn SLA Tag Color (Trễ Hạn: Màu Đỏ, Tới Hạn: Màu Vàng). Ngữ cảnh `sla_deadline` vượt quá định mức cấu hình buộc phải thực thi cơ chế làm nền báo hiệu cấp thiết (Highlight background). | **Developer 2** (Fullstack) | Cao |
| **T4.2** | **Đồng Bộ Hoạt Họa Khóa Tài Nguyên (Resource Lock Feedback)** | - Kịch bản Click "Nhận Đơn". Method State Update thay đổi thành Async Request.<br>- Phản hồi khi đón nhận HTTP 409 Conflict: Phóng chiếu Toast cảnh báo với luồng văn phong chuyên nghiệp *"Đơn từ hiện đang được thụ lý bởi chuyên viên khác. Hành động tự động hủy"*. Cập nhật UI biến biểu tượng nút thành trạng thái `<button disabled>` và hiển thị hình đại diện User Identifier đang nắm giữ. | **Developer 2** (Fullstack) | Cao |
| **T4.3** | **Kiến Trúc Tương Tác Kép Nội Tuyến (Split-View Data Panel)** | - Layout Desktop cung cấp Không gian đối chiếu hai ngăn: Cột Image Canvas hiển thị tệp tin nguồn và Tab Nội dung trích xuất bên phải.<br>- Tối ưu hóa trải nghiệm người dùng thông qua các phím tắt (Hotkeys) như `Tab` hoặc `Enter` nhằm thực hiện quy trình phê duyệt liên tục và hiệu quả (seamless and efficient). | **Developer 2** (Fullstack) | Trung bình |
| **T4.4** | **Trải Nghiệm Theo Dõi Mượt Mà (Progressive Timeline Tracker)** | - Màn hình Dashboard sinh viên dựng kết cấu Progress hình dọc trạng thái.<br>- Cơ chế Data Polling (SVR hoặc React Query) định mức 15s để làm mới trạng thái văn bản đang chạy tại tầng Background AI. Xử dụng Shimmer Skeleton để chỉ dấu hệ thống đang thực thi tính toán. | **Developer 1** (Fullstack) | Trung Bình |

---
**Kết luận:** Đề nghị Kỹ sư Phần mềm và QA kiểm soát sát sao các tham chiếu kiến trúc Logic (Validation Checks) đã định. Tuân thủ tuyệt đối chuẩn bảo mật Role-Based Control và kiến trúc Asynchronous Processing nhằm bảo vệ tính toàn vẹn của mô hình phần mềm Enterprise-grade.

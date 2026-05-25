# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Thiết kế Luồng hệ thống — System Workflow Design

**Người lập:** AI Software Design Engineer
**Tiêu chuẩn:** Professional — Từ Tổng Quan Đến Chi Tiết
**Ngôn ngữ ưu tiên:** Tiếng Việt (có dấu)

---

## 1. Luồng Hệ Thống Tổng Thể Bàn Giao (High-Level End-to-End Flow)

Luồng tổng quát (High-Level) mô tả vòng đời của một hồ sơ đề nghị (Administrative Request) kể từ thời điểm sinh viên khởi tạo và tải lên hệ thống cho đến khi hoàn tất phê duyệt cuối cùng và trích xuất kết quả hồ sơ.

```mermaid
sequenceDiagram
    autonumber
    actor SV as Sinh Viên (Student)
    participant Web as Web Portal (Next.js)
    participant BE as Backend Core (FastAPI)
    participant AI as AI Engine (Worker)
    participant DB as System Database
    actor Staff as Nhân viên Một cửa / Khoa
    actor Appr as Người phê duyệt (Lãnh đạo)

    SV->>Web: Đăng nhập & Chọn Upload ảnh đơn từ (hoặc điền E-Form)
    Web->>BE: POST Mẫu đơn tin (File/Payload)
    BE->>DB: Lưu trạng thái đơn [PENDING_AI]
    BE->>AI: Đẩy Message vào Message Queue (Redis/Celery)
    BE-->>Web: Trả về HTTP 202 Async (Tiếp nhận hệ thống)
    
    note over AI: Quá trình AI Bóc tách & Fetch Context
    AI->>AI: OCR Đọc văn bản từ ảnh chụp
    AI->>AI: LLM Phân loại Đơn & Bóc tách Tên, MSSV...
    AI->>BE: Gọi Internal Mock API lấy Context (Nợ phí, Lịch)...
    AI->>BE: Webhook / Result Return kèm mức độ tin cậy (Confidence) & Khuyến nghị (Recommendation)
    
    note over BE,DB: Luồng Auto-Routing
    BE->>DB: Tra cứu quy tắc Định tuyến (Department Routing)
    BE->>DB: Cập nhật CSDL trạng thái [ROUTED] & Lưu Dept_id
    BE-->>SV: Hệ thống Push Notification: "Đơn đã đến Phòng ban X"
    
    Staff->>Web: Truy cập Dashboard Nhân viên
    Web->>BE: Kéo danh sách đơn [ROUTED] thuộc Department của mình
    Staff->>Web: Kiểm tra file gốc đối chiếu với kết quả AI bóc tách
    Staff->>BE: Xác nhận tính hợp lệ / Chỉnh lại lỗi sai và bấm Xử lý
    BE->>DB: Update trạng thái [PROCESSING] / Bàn giao lên Cấp trên
    
    Appr->>Web: Truy cập màn hình Phê duyệt
    Appr->>BE: Bấm Duyệt / Từ chối (Kèm Lý do)
    BE->>DB: Cập nhật kết quả cuối cùng (APPROVED / REJECTED)
    BE-->>SV: Email + Push thông báo kết quả cuối cùng cho Sinh viên
```

**Sự thay đổi về giải pháp so với quy trình truyền thống:** Hệ thống tự động liên kết dữ liệu với SIS/ERP thông qua API. Do đó, chuyên viên và người phê duyệt có thể đối soát dữ liệu trực tiếp tại giao diện quản trị thay vì thực hiện truy vấn thủ công trên các hệ thống khác. Dữ liệu ngữ cảnh (Contextual Data) này được AI tổng hợp và hiển thị tại bảng điều khiển thông minh (Intelligent Dashboard) giúp tối ưu hóa tiến độ xử lý.

---

## 2. Các Luồng Nghiệp Vụ Chi Tiết (Detailed Workflows)

### 2.1 Luồng Xử Lý AI & Nhận Diện Đơn (AI Classification & OCR Pipeline)

Vì quá trình bóc tách bằng AI và OCR tiêu tốn nhiều thời gian và tài nguyên, hệ thống ứng dụng mô hình Worker-Background.

```mermaid
flowchart TD
    Start[Request tạo đơn từ SV] --> S3[Upload file ảnh lên Cloud Storage S3]
    S3 --> DB_Init[(Tạo Record: PENDING_AI)]
    DB_Init --> Enqueue>Đưa Job vào Redis Queue]
    
    Enqueue --> Worker[Celery Worker gắp Job]
    Worker --> OCR{Chạy OCR Engine?}
    OCR -- Chất lượng hình ảnh không đạt --> WorkerFail[Báo lỗi OCR Failed]
    WorkerFail -- Chuyển giao duyệt tay --> Status1[(Sửa Record: PENDING_REVIEW_MANUAL)]
    
    OCR -- Text Đọc Tốt --> LLM[Chạy LLM Model \n - Phân loại loại đơn\n - Trích xuất thực thể]
    LLM --> JSON[Trả cấu trúc JSON]
    JSON --> Config{Độ tin cậy > 80%?}
    
    Config -- YES (Tự tin cao) --> RouteProcess[Kích hoạt Luồng Auto-Routing]
    Config -- NO (Không chắc chắn) --> Status1
    
    RouteProcess --> End[Cập nhật trạng thái ROUTED]
```

**Mô tả:**
- Trong trường hợp hồ sơ đầu vào không đạt tiêu chuẩn về chất lượng hình ảnh (ảnh mờ, nhiễu) dẫn đến độ tin cậy trích xuất thấp (<80%), hệ thống sẽ thiết lập trạng thái hồ sơ về mức **Yêu cầu xác minh thủ công (Manual Review Required)** (`PENDING_REVIEW_MANUAL`) thay vì tự động hủy bỏ.

### 2.2 Luồng Cấu hình & Nộp E-Form Động (Visual Form Builder)

Tính năng Visual Form Builder cho phép đa dạng hóa cách thức tiếp nhận hồ sơ. Thay vì chỉ tải ảnh lên để chạy OCR/LLM, hệ thống ưu tiên cho Sinh viên nộp qua một mẫu đơn web cấu trúc (Schema-driven UI) do Quản trị viên thiết lập từ trước.

```mermaid
sequenceDiagram
    actor Admin as Quản trị viên (Admin)
    participant Web as Portal (Engine sinh Form trực quan)
    participant BE as Backend API
    participant DB as System Database (JSONB)
    actor SV as Sinh viên

    Admin->>Web: Tạo "Loại Đơn X" & Cấu hình các trường (Field Types)
    Web->>BE: POST /api/admin/document-types (Kèm `form_schema` JSON)
    BE->>DB: Lưu Schema vào bảng DocumentTypes (JSONB)
    
    SV->>Web: Truy cập "Nộp đơn mới" -> Chọn "Loại Đơn X"
    Web->>BE: GET /api/v1/document-types/X
    BE-->>Web: Trả về JSON Schema
    Web->>Web: Engine Form động Render UI (Input, Radio, Checkbox, Files...)
    SV->>Web: Điền thông tin và Upload minh chứng -> Bấm Nộp
    Web->>Web: Client-side Validation (Check rỗng, format email/phone)
    Web->>BE: POST /api/v1/documents (Kèm payload `form_data` JSON)
    BE->>BE: Thực thi Server-side Validation: Đối chiếu `form_data` với `form_schema` gốc
    alt Vi phạm Schema (Thiếu trường bắt buộc, sai định dạng)
        BE-->>Web: Lỗi 422 Unprocessable Entity (Kèm mảng Validation Errors)
    else Hợp lệ
        BE->>DB: Lưu Bản ghi Đơn mới (Trạng thái SUBMITTED) và chuyển qua bước Auto-Routing
    end
```
- **Validation Kép (Dual Validation):** Hệ thống không được phép tin tưởng Client. Do đó, logic kiểm tra tính đúng đắn được thực hiện ở Frontend (cải thiện UI/UX) và bảo vệ nghiêm ngặt ở Backend (chặn tấn công Bypass). Dữ liệu sau khi nạp vào sẽ được lưu trong bảng Document dưới cột dạng `JSONB`.

### 2.3 Luồng Định Tuyến Mở màn Bước 1 (Dynamic Routing Initialization)

Ngay sau khi AI nhận diện được chính xác **Loại Đơn** (ví dụ: "Đơn xin vắng thi"), Backend tiến hành kích hoạt chu trình xử lý M-bước do Admin cấu hình.

```mermaid
flowchart LR
    A[AI bóc tách xong] -->|Lấy Document_Type_ID| B[(Truy xuất bảng Document_Types)]
    B -->|Đọc file JSON Config| C{Tải cấu hình 'workflow_steps'}
    C --> D[Chỉ định current_step_index = 0]
    D --> E[Lấy Mốc Phòng ban ở Bước 0]
    E --> F[Cập nhật current_dept_id trỏ về Phòng Bước 0]
    F --> G[Gắn nhãn STATUS: ROUTED_STEP_X]
    G --> H[Gửi Push Notif / Email cho Staff tại đây]
```

- **Cơ chế định tuyến động:** Hệ thống không thực hiện ánh xạ (mapping) cứng. Thay vào đó, AI thực hiện chức năng khởi tạo hồ sơ tại điểm tiếp nhận mục tiêu (Step Index 0) dựa trên cấu hình chu trình xử lý (Workflow configuration). Các bước phê duyệt kế tiếp sẽ được điều phối bởi chuyên viên thụ lý (Human-in-the-loop).

### 2.4 Luồng Quản Lý Bổ Sung & Từ Chối Đơn (Staff & Approver Lifecycle)

Khi Đơn được đẩy tới màn hình của Người phê duyệt, không phải lúc nào đơn cũng được đồng ý ngay. Có luồng ngoại lệ Yêu Cầu Bổ Sung Thông Tin.

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Mới khởi tạo
    DRAFT --> PENDING_AI: Upload File/Submit
    PENDING_AI --> ROUTED_STEP_X: AI nạp Đơn vào Vạch Xuất Phát (Hộp thư của Phòng)
    PENDING_AI --> PENDING_REVIEW_MANUAL: AI cảnh báo mờ/lỗi
    PENDING_REVIEW_MANUAL --> ROUTED_STEP_X: Staff Một cửa gán vào luồng
    
    ROUTED_STEP_X --> PROCESSING_CLAIMED: Staff (Phòng hiện tại) bấm NHẬN XỬ LÝ (Khóa Đơn)
    PROCESSING_CLAIMED --> ROUTED_STEP_X: Hủy Nhận (Unclaim - Thả lại vào hòm thư chung)
    
    PROCESSING_CLAIMED --> CHECK_NEXT_STEP: Approver / Staff Bấm Duyệt
    
    CHECK_NEXT_STEP --> ROUTED_STEP_X: Còn bước (Update current_dept_id, Tăng Index)
    CHECK_NEXT_STEP --> APPROVED_FINAL: Hết bước duyệt (Đây là Phòng cuối)
    
    APPROVED_FINAL --> [*]
    
    PROCESSING_CLAIMED --> REJECT_ROUTING: Bấm Từ chối (Đọc cấu hình on_reject)
    
    REJECT_ROUTING --> REJECTED: action = TERMINAL_REJECT
    REJECTED --> [*]
    
    REJECT_ROUTING --> NEEDS_UPDATE: action = RETURN_TO_STUDENT
    NEEDS_UPDATE --> PROCESSING_CLAIMED: SV bổ sung nội dung
    
    REJECT_ROUTING --> ROUTED_STEP_X: action = ROUTE_TO_STEP (về tuyến trước)
    REJECT_ROUTING --> PROCESSING_OTHER: action = ROUTE_TO_DEPT (chuyển ban khác)
```

**Mô tả:**
- **Quy trình Từ chối Động (Dynamic Rejection Routing):** Thay vì bác bỏ hồ sơ ngay lập tức gây ảnh hưởng đến trải nghiệm người dùng, hệ thống cung cấp 4 nhánh rẽ thông minh qua cấu hình `on_reject`. Dựa vào tùy chọn của Admin, đơn vừa bị từ chối có thể được trả cho sinh viên bổ sung (`NEEDS_UPDATE`), quay về bước thủ tục trước (`ROUTE_TO_STEP`), chuyển luồng kiểm tra đặc biệt (`ROUTE_TO_DEPT`) hoặc hủy hẳn (`TERMINAL_REJECT`).
- Sau khi sinh viên cập nhật dữ liệu hồ sơ ở trạng thái `NEEDS_UPDATE`, hệ thống sẽ luân chuyển trạng thái về phiên xử lý (`PROCESSING`) của đúng phòng ban đang đòi hỏi bổ sung.

### 2.5 Luồng Xử Lý Chống Sai Vượt Quyền Hành (Cross-Department Guard Flow)

Hệ thống thiết lập cơ chế kiểm soát truy cập (Access Control) nhằm đảm bảo hồ sơ chỉ được tiếp cận và xử lý bởi các đơn vị có thẩm quyền được chỉ định.

```mermaid
sequenceDiagram
    participant App as Staff Web App
    participant Mid as Auth Middleware (FastAPI Guard)
    participant DB as System Database

    App->>Mid: API Request (Lấy/Sửa Đơn Doc123) kèm Token
    Mid->>Mid: Decode JWT -> Lấy `User.Dept_ID` (Gọi là X)
    Mid->>DB: Query `current_dept_id` của bản ghi Doc123
    DB-->>Mid: Trả về phòng ban hiện tại (Gọi là Y)
    
    alt X == Y (Trùng khớp)
        Mid->>App: 200 OK (Cho phép Request được thực thi)
    else X != Y (Sai thẩm quyền)
        Mid->>App: 403 Forbidden (Chặn và lưu Security Log)
    end
```

1. App (Staff Request) gọi API GET / PATCH Đơn có ID là `Doc123`.
2. Middleware truy xuất JWT Token, giải mã biến `User.Dept_ID` (Mã phòng ban của anh Staff này). *Lưu ý: Theo cơ chế Department-Scoped RBAC, tài khoản STAFF/APPROVER bắt buộc phải được gán `Dept_ID`.*
3. Query DB Table `Documents` để lấy `current_dept_id` của bản record `Doc123`.
4. So sánh `User.Dept_ID == current_dept_id`. 
   - Trường hợp khớp: Cho phép xem và thay đổi.
   - Trường hợp lệch (Ví dụ Đơn ở Khoa CNTT mà nhân viên Khoa Kinh Tế đòi xem): Trả về lỗi `HTTP 403 Forbidden` và log lại Security Alert.

### 2.6 Luồng Tự Động SLA Watchdog (SLA Escalation Flow)

Nhằm đảm bảo các Phòng ban và các phòng khoa không ngâm đơn của sinh viên.

```mermaid
flowchart TD
    Cron((Cronjob Scheduler\nQuét mỗi 30 phút)) --> GetDocs[Kéo danh sách đơn đang ROUTED / PROCESSING]
    GetDocs --> Calc{Tính toán:\nThời điểm mở đơn\n+ SLA_hours}
    
    Calc -- "Vẫn còn xa mốc" --> Skip[Bỏ qua]
    Calc -- "Chỉ còn <= 4 tiếng" --> Warn[MỨC 1: Đánh cờ 'Urgent'\nlên màn hình Staff]
    Calc -- "Đã vượt quá mốc (Trễ hạn)" --> Escalate[MỨC 2: Tự động gửi Email báo cáo\nTrưởng Phòng/Trưởng Khoa]
```

- **Hoạt động nền (Cronjob):** Một tác vụ quét tự động (Scheduler) cứ 30 phút rà soát toàn bộ DB bảng `Documents` đang có trạng thái `ROUTED` hoặc `PROCESSING`.
- Nó so sánh khoảng cách giữa thời gian hiện hành (`NOW()`) so với thời gian mở đơn sinh viên cộng với giới hạn thời gian cam kết `Document_Type.sla_hours` (Viết tắt SLA).
- **Mức Cảnh báo 1 (Urgent):** Khi thời hạn còn lại dưới ngưỡng 4 giờ so với SLA, hệ thống tự động gán nhãn "Khẩn cấp" và thực hiện chỉ thị trực quan trên giao diện ứng dụng để ưu tiên xử lý.
- **Mức Cảnh báo 2 (Escalation):** Nếu hồ sơ vượt quá thời hạn cam kết cam kết mà không được phê duyệt, hệ thống kích hoạt cơ chế tự động gửi thông báo báo cáo (Escalation alert) đến cấp quản lý định danh (Trưởng đơn vị). Đồng thời, dữ liệu này sẽ được tổng hợp tại báo cáo "Điểm nghẽn hệ thống (Workflow Bottlenecks)" dành cho quản trị viên.

---
**Kết luận Bước Đặc Tả Workflow:**
Các sơ đồ luồng hệ thống trên kết dính những tài liệu cấu trúc dữ liệu, RESTful API, cũng như mô tả nghiệp vụ (PRD). Workflow thể hiện rất rõ từ luồng hạnh phúc (Happy Path) cho đến những ngoại lệ (AI phân loại trễ, sinh viên nộp sai, quá hạn SLA) đáp ứng tính sẵn sàng cao áp dụng cho hệ thống lõi giáo dục ở Việt Nam.

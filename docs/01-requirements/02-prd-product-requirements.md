# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước 2: PRD — Product Requirements Document

**Người lập:** AI Software Design Engineer  
**Ngày tạo:** 04/04/2026  
**Dựa trên:** Bước 1 — Research Brief (AI20K-013)

---

## MỤC LỤC

1. [User Stories](#1-user-stories)
2. [Functional Requirements](#2-functional-requirements)
3. [Non-Functional Requirements (Bổ sung)](#3-non-functional-requirements-bổ-sung)
4. [Luồng xử lý chính — System Flow (Bổ sung)](#4-luồng-xử-lý-chính--system-flow-bổ-sung)
5. [Data Model sơ bộ (Bổ sung)](#5-data-model-sơ-bộ-bổ-sung)
6. [Phân kỳ triển khai MVP (Bổ sung)](#6-phân-kỳ-triển-khai-mvp-bổ-sung)

---

## 1. User Stories

Viết theo format chuẩn: **"Là [role], tôi muốn [action] để [benefit]"**

### 1.1 Sinh viên (Student)

| ID | User Story | Priority |
|---|---|---|
| US-S01 | Là **sinh viên**, tôi muốn **số hóa (digitalize) và tải hồ sơ lên hệ thống trực tuyến** để **tối ưu hóa quy trình nộp hồ sơ từ xa (remote submission)**. | Must |
| US-S02 | Là **sinh viên**, tôi muốn **hệ thống tự nhận diện loại đơn từ ảnh chụp** để **tôi không phải tự chọn đúng loại form (dễ chọn nhầm)**. | Must |
| US-S03 | Là **sinh viên**, tôi muốn **truy vấn trạng thái hồ sơ theo thời gian thực (real-time tracking)** để **giảm thiểu nhu cầu truy vấn trực tiếp tại đơn vị tiếp nhận**. | Must |
| US-S04 | Là **sinh viên**, tôi muốn **nhận thông báo thay đổi trạng thái qua các kênh tự động** để **đảm bảo tính cập nhật thông tin kịp thời (timely updates)**. | Should |
| US-S05 | Là **sinh viên**, tôi muốn **xem lịch sử tất cả đơn đã nộp** để **dễ tra cứu lại khi cần**. | Should |
| US-S06 | Là **sinh viên**, tôi muốn **chỉnh sửa/bổ sung hồ sơ khi bị yêu cầu** để **không phải tạo đơn mới từ đầu**. | Should |
| US-S07 | Là **sinh viên**, tôi muốn **chọn loại đơn và điền trực tiếp vào một Visual Form điện tử tự sinh (dynamic E-Form render đúng các trường của đơn đó)** để **thao tác nộp đơn chuẩn xác, không bị rò rỉ hoặc thiếu thông tin**. | Must |

### 1.2 Nhân viên Phòng Đào tạo (Staff / Operator)

| ID | User Story | Priority |
|---|---|---|
| US-O01 | Là **nhân viên**, tôi muốn **hệ thống tự phân loại đơn và điều hướng đến đúng phòng/khoa** để **tôi không phải đọc-phân loại thủ công từng đơn**. | Must |
| US-O02 | Là **nhân viên**, tôi muốn **xem thông tin sinh viên (MSSV, tên, khoa) đã được AI trích xuất sẵn** để **tôi không phải nhập lại bằng tay**. | Must |
| US-O03 | Là **nhân viên**, tôi muốn **sở hữu bảng điều khiển (dashboard) tổng quan dưới hình thức phân nhóm (swimlanes)** và **sắp xếp theo mức độ cấp thiết (SLA deadline priority)** để **xác định thứ tự ưu tiên xử lý hồ sơ một cách khoa học**. | Must |
| US-O04 | Là **nhân viên**, tôi muốn **chỉnh sửa/sửa lỗi kết quả AI trích xuất** khi máy nhận sai để **đảm bảo chính xác trước khi xử lý**. | Must |
| US-O05 | Là **nhân viên**, tôi muốn **chuyển đơn đang cầm sang phòng/khoa khác** khi AI điều hướng chưa đúng để **đảm bảo đơn đi đúng luồng xử lý**. | Should |
| US-O06 | Là **nhân viên**, tôi muốn **lọc/tìm kiếm đơn** theo loại, ngày, trạng thái, khoa để **tìm nhanh đơn cần xử lý**. | Should |
| US-O07 | Là **nhân viên**, tôi muốn **thực hiện cơ chế chiếm quyền xử lý (claim/lock) hồ sơ** để **ngăn ngừa xung đột truy cập đồng thời (concurrency conflict) trong quy trình nghiệp vụ**. | Must |
| US-O08 | Là **nhân viên**, tôi chỉ muốn **nhìn thấy và xử lý các hồ sơ được điều hướng đến đúng phòng ban của tôi (Department-Scoped Access)** để **đảm bảo bảo mật thông tin và không bị ngợp bởi các đơn không liên quan**. | Must |

### 1.3 Lãnh đạo Khoa / Người phê duyệt (Approver)

| ID | User Story | Priority |
|---|---|---|
| US-A01 | Là **người phê duyệt**, tôi muốn **nhận thông báo về các hồ sơ tồn đọng cần xử lý** để **đảm bảo tính toàn vẹn và thực thi đúng thời hạn quy định (SLA compliance)**. | Must |
| US-A02 | Là **người phê duyệt**, tôi muốn **xem thông tin context sinh viên** (điểm, lịch sử đơn trước) **bên cạnh nội dung đơn** để **ra quyết định chính xác hơn**. | Should |
| US-A03 | Là **người phê duyệt**, tôi muốn **duyệt/từ chối đơn kèm ghi chú lý do** để **sinh viên hiểu rõ kết quả**. | Must |
| US-A04 | Là **người phê duyệt**, tôi muốn **thực thi phê duyệt trên thiết bị di động** để **tăng cường khả năng xử lý linh hoạt (mobility)**. | Should |

### 1.4 Quản trị viên hệ thống (Admin)

| ID | User Story | Priority |
|---|---|---|
| US-AD01 | Là **admin**, tôi muốn **cấu hình động các trường thông tin (Field Types) qua Visual Form Builder và quy trình phê duyệt tùy chỉnh** để **thiết kế mẫu đơn trực quan như Google Forms, chuẩn hóa luồng nhập liệu toàn trường**. | Must |
| US-AD02 | Là **admin**, tôi muốn **quản lý tài khoản người dùng** (SV, NV, Approver) và **phân quyền truy cập (bắt buộc gắn phòng ban cho Staff/Approver)** để **đảm bảo hệ thống phân định rõ ràng phạm vi xử lý**. | Must |
| US-AD03 | Là **admin**, tôi muốn **xem báo cáo thống kê** (thời gian xử lý trung bình, tỷ lệ đúng phòng, đơn tồn đọng) để **báo cáo lãnh đạo và cải tiến quy trình**. | Should |
| US-AD04 | Là **admin**, tôi muốn **quản lý các phòng ban/khoa (Departments/Faculties)** tham gia luồng xử lý đơn (thêm, sửa, xóa, cấu hình) để **cập nhật nhanh khi trường thay đổi cơ cấu tổ chức ở đơn vị tiếp nhận**. | Must |
| US-AD05 | Là **admin**, tôi muốn **cấu hình luồng rẽ nhánh khi đơn bị từ chối ở mỗi bước (Dynamic Rejection Routing)** để **quyết định xem hồ sơ sẽ trả về sinh viên, trả về tuyến trước hay bị hủy bỏ vĩnh viễn tùy theo đặc thù của từng loại thủ tục**. | Must |

---

## 2. Functional Requirements

### 2.1 Core Features (Bắt buộc — MVP)

| # | Tính năng | Mô tả chi tiết |
|---|---|---|
| F01 | **Upload đơn (Scan/Ảnh/PDF)** | SV có thể tải lên file ảnh (JPG/PNG), scan (PDF) hoặc chụp trực tiếp từ camera điện thoại. Hỗ trợ tối đa 10MB/file. |
| F02 | **OCR — Trích xuất văn bản** | Hệ thống tự động trích xuất toàn bộ text từ ảnh/scan đơn. Hỗ trợ tiếng Việt có dấu. Engine: Tesseract hoặc Google Vision API. |
| F03 | **AI Classify — Phân loại loại đơn** | Dùng NLP model (PhoBERT/LLM) phân loại nội dung đơn vào 1 trong 15+ loại. Hiển thị kết quả kèm confidence score. Nếu confidence < 80%, đánh dấu "Cần xác nhận thủ công". |
| F04 | **Auto-extract & Check minh chứng** | Trích xuất tự động: Tên, MSSV... AI tự động phân tích file đính kèm để phát hiện việc hồ sơ bị thiếu minh chứng/thông tin (VD: giấy nhập viện thiếu mộc). |
| F05 | **Auto-route đến đúng bộ phận** | Dựa trên loại đơn đã classify, tự động gán đơn về đúng phòng/khoa/người xử lý theo bảng mapping cấu hình sẵn. |
| F06 | **Giao diện sinh Form động (E-Form Renderer)** | Thay vì chỉ upload ảnh, SV lựa chọn loại đơn. Hệ thống dựa vào JSON schema của loại đơn đó để sinh ra giao diện nhập liệu trực quan đính kèm validate. |
| F07 | **SV Portal — Theo dõi trạng thái** | Giao diện cho SV xem real-time trạng thái đơn: Đã tiếp nhận → Đang xử lý → Chờ phê duyệt → Hoàn thành / Từ chối. Timeline dạng stepper. |
| F08 | **Phân quyền truy cập & Cơ chế Khóa (Department-Scoped RBAC & Lock)** | Giao diện quản trị Swimlane hiển thị chính xác hồ sơ theo `dept_id` của nhân viên. Nhân viên phòng A bị chặn (403) hoàn toàn nếu cố truy cập hồ sơ phòng B. Cơ chế chiếm quyền (Claim/Lock) chặn xử lý trùng lặp. |
| F09 | **Phê duyệt đơn (Approve/Reject)** | Người phê duyệt xem nội dung đơn + thông tin trích xuất, chọn Duyệt hoặc Từ chối kèm ghi chú. Hỗ trợ đa cấp bậc phê duyệt tùy biến nhờ cấu hình FSM. |
| F10 | **Thông báo (Notifications)** | Gửi email/push notification khi: đơn được tiếp nhận, đơn thay đổi trạng thái, đơn bị từ chối, đơn cần bổ sung thông tin. |
| F11 | **Quản lý Hệ thống Tổ chức (Dynamic Depts)** | Admin quản lý cấu hình các "Điểm chạm" (Phòng/Khoa) tham gia xử lý thủ tục hành chính. Đây là dữ liệu động nền tảng cho hệ thống Workflow định tuyến đơn. |
| F12 | **Tích hợp Dữ liệu Ngữ cảnh (Contextual Data Integration)** | Kết nối với hệ thống ngoại vi (ERP/SIS) để truy xuất dữ liệu đối soát hỗ trợ hệ thống ra quyết định (Decision Support System - DSS). |
| F13 | **Kiến trúc Quy trình N-Bước (Dynamic Workflow Builder)** | Cấu hình linh hoạt chuỗi luân chuyển trạng thái (N-Step). Bao gồm cả cơ chế **Rejection Routing** (quyết định đường đi của đơn khi bị từ chối: trả mốc trước, trả SV, hủy bỏ khối). Tương lai sẵn sàng thay thế khâu bằng AI Auto-trigger. |
| F14 | **Visual Form Builder Engine (Google Forms - style)** | Admin định nghĩa các loại trường cho một loại đơn. Hỗ trợ đầy đủ: Short answer, Paragraph, Checkboxes, Dropdown, File upload. Tích hợp chặt chẽ cơ chế Schema Validation chuẩn JSON Schema. |

### 2.2 Nice-to-have Features (Mở rộng — Phase 2+)

| # | Tính năng | Mô tả |
|---|---|---|
| N01 | **AI Chatbot hỗ trợ SV** | Chatbot trả lời tự động: "Đơn kiểu này nộp ở đâu?", "Cần giấy tờ gì?", "Đơn em đang ở bước nào?". Tích hợp LLM. |
| N02 | **Tích hợp SIS (Student Information System)** | Kéo data sinh viên (điểm, học phí, lịch sử) từ hệ thống quản lý đào tạo để hiển thị context cho người duyệt. |
| N03 | **Analytics Dashboard nâng cao** | Biểu đồ: thời gian xử lý trung bình theo loại đơn, khoa xử lý nhanh/chậm nhất, heatmap mùa cao điểm, SLA compliance rate. |
| N04 | **Chữ ký điện tử (E-Signature)** | Người phê duyệt ký số trực tiếp trên hệ thống, tạo bản PDF có chữ ký điện tử trả về cho SV. |
| N05 | **Quản lý Template đơn** | Admin tạo/sửa/xóa template đơn mới với drag-and-drop form builder. Không cần developer. |
| N06 | **Hỗ trợ Offline / Low-bandwidth** | Cho phép SV chụp ảnh đơn khi offline, tự động upload khi có mạng trở lại (PWA). |
| N07 | **Feedback & Rating** | SV đánh giá trải nghiệm xử lý đơn sau khi hoàn thành (1-5 sao + comment). |
| N08 | **AI Chatbot Text-to-SQL** | Chatbot tư vấn quy trình tương tác bằng hội thoại, lấy dữ liệu luồng quy trình trực tiếp từ cơ sở dữ liệu để trả lời câu hỏi tức thời cho SV/Staff. |
| N09 | **AI Fraud Detection** | Nhận diện chỉnh sửa Photoshop/AI Generative giả mạo file minh chứng (sửa điểm, giấy báo ốm viện). |

---



## 3. Non-Functional Requirements (Bổ sung)

| Yêu cầu | Mức chỉ tiêu |
|---|---|
| **Performance** | Thời gian OCR + Classify < 10 giây/đơn |
| **Availability** | Uptime >= 99.5% (cho phép ~4h downtime/tháng) |
| **Scalability** | Hỗ trợ tối thiểu 500 concurrent users (mùa cao điểm) |
| **Security** | Mã hóa dữ liệu SV (encryption at rest + in transit), role-based access control |
| **Usability** | SV nộp đơn xong trong < 2 phút (kể cả chụp ảnh), NV xử lý 1 đơn < 3 phút |
| **Responsive** | Hoạt động tốt trên mobile (>70% SV dùng smartphone) |
| **AI Accuracy** | Classification accuracy > 95% sau 3 tháng training |
| **Data Retention** | Lưu trữ hồ sơ tối thiểu 5 năm theo quy định giáo dục |
| **Audit Trail** | Ghi log mọi hành động: ai làm gì, lúc nào, trên đơn nào |

---

## 4. Luồng xử lý chính — System Flow (Bổ sung)

### 4.1 Cấu trúc cơ quan tiếp nhận đơn tại Đại học Việt Nam (Context)

Trong hệ thống giáo dục đại học tại Việt Nam, luồng công việc hành chính của sinh viên thường liên quan đến các cấp đơn vị xử lý sau:
1. **Phòng ban chức năng (Administrative Departments):** Các phòng ban chuyên trách trực thuộc Ban Giám hiệu quản lý chung toàn trường.
   - *Phòng Đào tạo (Academic Affairs):* Xử lý thủ tục về học tập, bảng điểm, đăng ký môn học, bảo lưu, thôi học.
   - *Phòng Công tác Sinh viên (Student Affairs):* Xử lý thủ tục chế độ chính sách, xác nhận thẻ sinh viên, quy chế kỷ luật, vay vốn, học bổng.
2. **Khoa chuyên môn (Academic Faculties):** Xử lý sự vụ liên quan đến học thuật/sinh viên theo từng ngành cụ thể.
   - *Văn phòng Khoa:* Thường là đầu mối ban đầu cho nhiều loại đơn từ (ví dụ: xin vắng thi, xác nhận cố vấn học tập, điểm rèn luyện). Khoa là đơn vị quản lý chuyên môn có cấp bậc ngang hàng các Phòng ban và trực tiếp báo cáo lên Ban Giám hiệu, **không phải** là một đơn vị trực thuộc Phòng ban. Tuy nhiên, trong mô hình hệ thống Workflow, Văn phòng Khoa sẽ được kiến trúc hóa như một **Đơn vị tiếp nhận (Department/Node)** tương đương các Phòng ban chức năng để định tuyến đơn.
3. **Bộ phận Một Cửa (One-Stop Shop):** Giao diện vật lý hoặc cổng thông tin số giúp quy tụ mọi thủ tục hành chính. Bộ phận này tiếp nhận và phân phối hồ sơ về lại các Phòng/Khoa kể trên. (Hệ thống AI này đóng vai trò One-Stop Shop trên không gian số).

### 4.2 Luồng TO-BE (Quy trình mới với hệ thống)

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│ SV upload   │────>│  OCR Engine  │────>│  AI Classifier  │
│ ảnh/scan    │     │ (extract     │     │  (phân loại     │
│ hoặc eForm  │     │  text VN)    │     │   15+ loại đơn) │
└─────────────┘     └──────────────┘     └────────┬────────┘
                                                   │
                                         ┌─────────▼─────────┐
                                         │  AI Info Extractor │
                                         │  (Tên, MSSV, Khoa,│
                                         │   Lý do, Ngày)    │
                                         └─────────┬─────────┘
                                                   │
            ┌──────────────────────────────────────▼──────┐
            │            AUTO-ROUTING ENGINE               │
            │  Loại đơn → Mapping → Phòng/Khoa xử lý     │
            │  (confidence >= 80%: auto | < 80%: manual)  │
            └────────────────────┬────────────────────────┘
                                 │
              ┌──────────────────▼──────────────────┐
              │         NV PHÒNG ĐÀO TẠO           │
              │  • Xem file gốc + info trích xuất   │
              │  • Xác nhận/sửa lỗi AI              │
              │  • Chuyển đến người phê duyệt       │
              └──────────────────┬──────────────────┘
                                 │
              ┌──────────────────▼──────────────────┐
              │       NGƯỜI PHÊ DUYỆT (Khoa)       │
              │  • Xem đơn + context SV             │
              │  • Duyệt / Từ chối + ghi chú       │
              └──────────────────┬──────────────────┘
                                 │
              ┌──────────────────▼──────────────────┐
              │       HOÀN THÀNH                    │
              │  • Thông báo SV kết quả             │
              │  • Lưu trữ hồ sơ số                │
              │  • Cập nhật dashboard + analytics   │
              └────────────────────────────────────┘
```

### 4.3 Quy tắc Auto-Routing

| Loại đơn (AI Classify output) | Đơn vị xử lý | Người phê duyệt |
|---|---|---|
| Xin phép nghỉ học | Phòng Công tác SV | Cố vấn học tập |
| Xin xác nhận sinh viên | Phòng Đào tạo | Trưởng phòng ĐT |
| Xin cấp transcript | Phòng Đào tạo | Auto (không cần duyệt) |
| Bảo lưu kết quả | Phòng Đào tạo | Phó Trưởng Khoa + Phòng ĐT |
| Chuyển ngành | Phòng Đào tạo | Trưởng Khoa cũ + Trưởng Khoa mới |
| Khiếu nại điểm | Khoa chuyên môn | Trưởng Bộ môn |
| Xin gia hạn nộp bài | Khoa chuyên môn | Giảng viên phụ trách |
| Xin học bổng | Phòng CTSV | Hội đồng xét học bổng |

---

## 5. Data Model sơ bộ (Bổ sung)

### 5.1 Các Entity chính

```
┌───────────────┐     ┌───────────────┐     ┌───────────────┐
│   Student     │     │   Document    │     │  Department   │
├───────────────┤     ├───────────────┤     ├───────────────┤
│ student_id PK │◄───┐│ doc_id PK     │    ┌│ dept_id PK    │
│ mssv          │    ││ student_id FK │    ││ name          │
│ full_name     │    ││ doc_type_id FK│    ││ code          │
│ faculty       │    ││ status        │    │└───────────────┘
│ class         │    ││ file_url      │    │
│ email         │    ││ ocr_text      │    │ ┌───────────────┐
│ phone         │    ││ ai_confidence │    │ │  DocType      │
└───────────────┘    ││ extracted_data│    │ ├───────────────┤
                     ││ routed_to FK ─┼────┘ │ type_id PK    │
                     ││ created_at    │      │ name          │
                     ││ updated_at    │      │ route_to FK   │
                     │└───────────────┘      │ approval_chain│
                     │                       └───────────────┘
                     │
                     │ ┌───────────────┐     ┌───────────────┐
                     │ │  Approval     │     │   User        │
                     │ ├───────────────┤     ├───────────────┤
                     └─│ doc_id FK     │     │ user_id PK    │
                       │ approver FK ──┼────>│ username      │
                       │ action        │     │ role          │
                       │ comment       │     │ dept_id FK    │
                       │ timestamp     │     └───────────────┘
                       └───────────────┘
```

---

## 6. Phân kỳ triển khai MVP (Bổ sung)

| Phase | Thời gian | Nội dung | Output |
|---|---|---|---|
| **Phase 0 — Foundation** | Tuần 1-2 | Setup hạ tầng, database, authentication, deploy pipeline | Backend skeleton + DB schema |
| **Phase 1 — AI Core** | Tuần 3-5 | OCR engine, AI classifier (train trên dataset mẫu), info extraction | AI API endpoints hoạt động |
| **Phase 2 — Student Portal** | Tuần 4-6 | Upload đơn, E-form, tracking trạng thái, notification | SV có thể nộp + theo dõi đơn |
| **Phase 3 — Staff + Approver** | Tuần 5-7 | Dashboard NV, xử lý đơn, phê duyệt, routing engine | NV + Approver xử lý đơn end-to-end |
| **Phase 4 — Polish + Test** | Tuần 7-8 | Bug fix, UAT với 1 khoa pilot, fine-tune AI, load test | Ready for pilot deployment |
| **Phase 5 — Pilot** | Tuần 9-12 | Triển khai thử với 1-2 khoa, thu thập feedback, cải tiến | Production pilot |

---

## (Bổ sung) Sáng tạo: Tính năng người dùng không nói nhưng thực sự cần

> *"Thêm tính năng mà đề không nói nhưng user thực tế sẽ cần. Đây là điểm cộng lớn."*

| # | Tính năng sáng tạo | Vì sao cần? |
|---|---|---|
| 1 | **Smart Duplicate Detection** — Phát hiện SV nộp trùng đơn | SV hay nộp lại đơn khi không thấy phản hồi. Nếu không detect, NV xử lý 2 lần lãng phí. |
| 2 | **AI Confidence Badge** — Hiển thị "độ tin cậy" cho NV | Khi AI classify 98% thì NV yên tâm, khi 65% thì NV biết cần kiểm tra kỹ. Minh bạch AI giúp tạo trust. |
| 3 | **SLA Timer** — Đồng hồ đếm ngược cho mỗi đơn | Hiển thị rõ "Đơn này còn 4h nữa hết SLA". Tạo urgency cho NV xử lý đúng hạn. |
| 4 | **Yêu cầu bổ sung (Request Info)** — NV yêu cầu SV gửi thêm giấy tờ | Thay vì từ chối hẳn, cho phép "pause" đơn và yêu cầu SV upload thêm tài liệu. Giảm friction. |
| 5 | **Bulk Approval** — Duyệt hàng loạt đơn cùng loại | Cuối kỳ có 50 đơn xin xác nhận SV giống nhau, approver có thể "chọn tất cả + Duyệt". Tiết kiệm rất nhiều thời gian. |
| 6 | **Escalation tự động** — Tự leo thang khi quá SLA | Nếu đơn quá 48h không ai xử lý, tự động escalate lên cấp trên + gửi alert. Không để đơn "rơi vào hố đen". |

---

**Kết luận Bước 2:**  
Tài liệu PRD này đã chi tiết hóa toàn bộ yêu cầu từ **User Stories** (4 nhóm người dùng, 20 stories) và **Functional Requirements** (10 core + 7 nice-to-have). Các phần bổ sung (Non-functional, System Flow, Data Model, Phân kỳ MVP, Tính năng sáng tạo) giúp team development có đủ ngữ cảnh để bắt tay vào thiết kế kỹ thuật và coding.

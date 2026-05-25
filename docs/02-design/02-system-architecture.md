# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước 3: Kiến Trúc Hệ Thống (System Architecture)

**Người báo cáo:** AI Software Design Engineer
**Dựa trên:** PRD - Product Requirements Document
**Trạng thái:** Chuyên nghiệp - Professional Standard

---

## 1. Thiết kế cấp độ Hệ thống (High-Level Architecture)

Kiến trúc tổng thể của hệ thống xoay quanh mô hình Client-Server chia tách bằng RESTful API, cộng hưởng cùng Data Pipeline và AI Processing asynchrony (hệ thống xử lý bất đồng bộ), đảm bảo hệ thống không bị "nghẽn cổ chai" (bottleneck) ngay cả trong những đợt cao điểm nộp đơn đầu học kỳ.

### 1.1 Khối Client (Frontend)
- **User Portal (Next.js):** Ứng dụng Web dành cho Sinh viên (nộp đơn, xem trạng thái) và Nhân viên/Giảng viên duyệt đơn. Tương tác với Backend qua các endpoint API JSON.

### 1.2 Khối Core Backend (FastAPI Endpoint Gateway & RBAC Enforcer)
- **Main API Server:** Xử lý xác thực JWT. **Hệ thống phân quyền (Auth Guard Layer)** chặn mọi truy cập sai phòng ban (Department-Scoped Access) và sai cấp bậc (Role-Step Matching).
- **Background Dispatcher:** Nếu xử lý hình ảnh lớn hoặc gọi LLM chậm, Gateway sẽ lập tức "nhả" một ID tham chiếu lại cho Client và gửi task xử lý thực sự tới Redis Message Queue.

### 1.3 Khối Xử lý Dữ liệu ngầm (AI Workers & Services)
- **Hàng đợi Redis (Queue):** Lưu trữ các tác vụ AI chờ thực thi.
- **Worker Node (FastAPI/Celery instances):** Chạy độc lập, lấy task từ Redis. Worker này chứa code LangChain pipe, tích hợp trực tiếp với **OCR Engine** (Tesseract) nội bộ và gửi request ra **OpenAI API** dạng external services. Nhận kết quả và cập nhật status vào DB.

### 1.4 Khối Lưu trữ (Data Persistence Layer)
- **PostgreSQL:** Lưu trữ thông tin định danh người dùng hệ thống, siêu dữ liệu file, thông tin JSON bóc tách từ form và quan trọng nhất là lịch sử dòng thời gian chạy của quy trình duyệt đơn (Audit Trail).

### 1.5 Khối Tích hợp (External Integrations - MVP)
- **Mock API Gateway:** Một service phụ trợ nội bộ giả lập các API của Core ERP/SIS Đại học. Cung cấp Dữ liệu Ngữ cảnh Context (lịch sử học phí, điểm danh, bảng điểm, vi phạm) cho hệ thống AI Query nhằm phục vụ quá trình Recommendation mà không cần chờ tích hợp hệ thống thật.

### 1.6 Khối Analytics & Trợ lý ảo (Phase 2)
- **Text-to-SQL Analytics Module:** Module sử dụng Agent LLM có khả năng truy vấn thẳng vào Read-Replica Database theo ngôn ngữ tự nhiên để cấp số liệu cho người quản trị và trả lời tự động những câu hỏi tra cứu quy trình từ người dùng (Chatbot).

---

## 2. Kiến trúc Thư mục Mã nguồn (Monorepo Architecture)

Dự án được tổ chức theo chuẩn **Monorepo**. Giúp Developer có thể tìm kiếm, thay đổi chéo các Schema quy ước chung nhanh chóng.

```text
ai20k-013-academic-workflow/
├── apps/
│   ├── frontend/                 # 🌐 Khối Giao diện Next.js
│   │   ├── src/
│   │   │   ├── app/              # Router Pages (Login, Dashboard, Form Upload...)
│   │   │   ├── components/       # Component Library tái sử dụng (Buttons, Modals)
│   │   │   ├── shared/           # Utils và Constant definitions chung 
│   │   │   └── services/         # Layer SDK HTTP methods để gọi API (Axios/Fetch) 
│   │   ├── public/
│   │   └── package.json
│   │
│   └── backend/                  # ⚙️ Khối Logic Lõi FastAPI
│       ├── app/
│       │   ├── api/              # Định tuyến REST APIs
│       │   │   ├── v1/endpoints/ # API controllers tách theo tài nguyên (auth, documents, stats)
│       │   │   └── dependencies/ # Logic Dependency Injection (Xác thực session, DB pool)
│       │   ├── core/             # Biến môi trường, config, Auth secrets
│       │   ├── db/               # PostgreSQL Connection pool & sessions lifecycle (Engine)
│       │   ├── models/           # 📦 Data Layer - SQLModel Python schemas (Bao gồm Validation)
│       │   │   ├── core_model.py
│       │   │   ├── user_model.py
│       │   │   └── doc_workflow_model.py
│       │   ├── services/         # 🧠 Service Layer - Business & Logic & AI Integrations 
│       │   │   ├── document_upload.py # Xử lý business khi nhận file ảnh từ client
│       │   │   ├── ocr_processor.py   # OCR Text Detection Module
│       │   │   ├── ai_vision_agent.py # Module gửi nhận & parse JSON từ OpenAI GPT-4o
│       │   │   └── workflow_engine.py # Auto-routing engine tìm ra "ai nên duyệt đơn này" 
│       │   └── main.py           # Entry point của ASGI Server (Uvicorn)
│       ├── tests/                # Pytest Suite
│       ├── requirements.txt
│       └── Dockerfile
│
│   └── ai-worker/                # 🧠 Khối Xử lý Nền (AI & Celery)
│       ├── src/
│       │   ├── worker.py         # Entry point nhận Consumer Job từ Redis Queue
│       │   ├── ocr_engine/       # OpenCV & Tesseract wrapper scripts
│       │   ├── agents/           # Tích hợp LangChain, LLM Prompts & Evidence Checks
│       │   └── utils/            # Logging với Correlation ID
│       ├── tests/
│       ├── requirements.txt      # Gói nặng: opencv-python, celery, langchain
│       └── Dockerfile
│
├── packages/                     # 📦 Các module chung khác
│   ├── shared-schema/            # Định dạng JSON Schema/Pydantic Models dùng chung (Backend <-> Worker)
│   ├── db-migrations/            # Mã nguồn Alembic (theo dõi thay đổi version cấu trúc DB)
│   └── openapi-gen/              # Scripts đồng bộ hóa Schema TypeScript dựa theo Swagger Back-end
│
├── docker-compose.yml            # Khởi tạo Development Môi trường trọn gói (DB, Cache, Local APIs...)
└── README.md
```

---

## 3. Luồng Tương tác Dữ liệu Chi tiết (Detailed Data Flow)

Cơ chế trích xuất tĩnh (Data Flow Pipeline) từ khi sinh viên tải ảnh giấy tờ đến khi nhân viên phòng ban nhìn thấy kết quả.

1. **User Action:** Sinh viên upload ảnh trên Portal. Hệ thống Next.js gửi API method `POST /api/v1/documents/upload`. Payload truyền dạng Multipart-Data để tối ưu binary file transfer.
2. **Gateway Reception:** Khối API Gateway (Tầng Controller của Backend) tiếp nhận. Nó validate token JWT, đảm bảo kích cỡ file hợp lệ. File tạm thời lưu vào Cloud Storage (như AWS S3/MinIO) hoặc Storage nội bộ, trả về địa chỉ `file_url`.
3. **Queue Initializing:** Gateway insert bản ghi Document mới vào bảng DB PostgreSQL (Trạng thái: "Processing"). Nó tạo Background Job vào Redis Queue với `document_id`. FastAPI liền nhanh chóng response status 202 Accepted cho máy tính của sinh viên, báo rằng đơn đã được thu và đang được AI phân tích. Tiết kiệm block port mạng.
4. **AI Parsing Routine (Worker Daemon):**
   - Instance FastAPI xử lý Worker (như Celery worker) nhận tín hiệu từ Redis và mở tài nguyên nhận task. 
   - Nó chạy qua OCR Component để thu thập ngữ cảnh thô (`ocr_text`).
   - Khởi tạo instance LLM qua Langchain `ai_vision_agent.py` và gửi kèm prompt phức tạp, URL hình ảnh, và `ocr_text`. Prompt bóc tách ra Output Model chuẩn Pydantic (Đảm bảo xuất chính xác JSON Output).
5. **Business Routing Decision:** Từ JSON trả về (ví dụ `{ "type": "Xin Bảo Lưu", "MSSV": "1234", "confidence": 0.96 }`), Hệ thống Router tra CSDL để xác định Khoa/Phòng chịu trách nhiệm duyệt. Nếu độ tự tin `confidence` > 0.85, hệ thống thay đổi trạng thái "Ready-for-Review" của nhánh tương ứng tại `workflow_engine.py` và update PostgreSQL.
6. **FSM Enforcement Engine:** Trong suốt quá trình Staff/Approver xử lý thủ công, `fsm_service.py` đọc cấu trúc `workflow_steps` JSON để điều hướng. Nếu Approve, đẩy sang phòng ban bước tiếp. Nếu Reject, đọc `on_reject` config để quay luồng (Dynamic Reject Routing) tùy biến theo ý định cấu hình của Admin.
7. **Frontend Update:** Frontend Client của Sinh Viên (có thể đang dùng setInterval polling hoặc SSE/WebSocket) liên tục theo dõi trạng thái. Khi trạng thái DB được cập nhật thành công, Client sẽ chuyển hiệu ứng trên UI "Đã nhận dạng thành công", cho phép sinh viên xem lại thông tin bóc tách. Thống báo cũng được gửi đến Phòng ban để nhân viên can thiệp xử lý.

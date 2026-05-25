# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước 3: Công Nghệ Sử Dụng (Tech Stack)

**Người báo cáo:** AI Software Design Engineer
**Dựa trên:** PRD - Product Requirements Document
**Trạng thái:** Chuyên nghiệp - Professional Standard

---

## 1. Tổng quan Công nghệ (Tech Stack Overview)

Dự án **Xử Lý Đơn Từ Tự Động (Academic Document Workflow)** yêu cầu năng lực xử lý văn bản ở mức cao (I/O chuyên sâu), tính ổn định, độ bảo mật và khả năng phân tích dữ liệu ứng dụng Trí Tuệ Nhân Tạo. Do đó, hệ thống được thiết kế chặt chẽ xoay quanh Core Backend bằng Python (linh hoạt với AI ecosystem) và Frontend bằng React hiện đại, kết nối thông qua RESTful API tiêu chuẩn.

---

## 2. Lựa chọn Công nghệ Môi trường Backend & Database

### 2.1 Backend Framework: FastAPI (Python 3.10+)
- **Lý do lựa chọn:**
  - **Tối ưu Asynchronous (Bất đồng bộ):** FastAPI hỗ trợ chuẩn ASGI (Asynchronous Server Gateway Interface), cho phép hệ thống cực kỳ nhẹ và nhanh khi thực hiện các Network I/O Calls tiêu tốn thời gian như request đến OpenAI, hoặc chạy OCR trong background.
  - **Validation & Serialization:** Cấu trúc chặt chẽ với Pydantic, tự động validate dữ liệu ra vào và sinh mã lỗi chi tiết.
  - **Tự động sinh tài liệu:** Tích hợp sẵn Swagger UI và ReDoc, hỗ trợ quá trình kết nối API giữa Frontend Team và Backend Team diễn ra liền mạch mà không cần viết doc thủ công.

### 2.2 Database System: PostgreSQL 
- **Lý do lựa chọn:**
  - Cơ sở dữ liệu quan hệ mã nguồn mở mạnh mẽ nhất hiện tại, tính ACID Compliance cực cao đảm bảo toàn vẹn dữ liệu cho các thông tin biểu mẫu quan trọng của Giáo dục (Điểm số, Đơn từ...).
  - Hỗ trợ tốt JSONB giúp khả năng mở rộng Schema cho các "Dynamic Forms" (Templates do admin tự định nghĩa) trong Phase 2 cực thuận tiện.

### 2.3 ORM & Database Modeling: SQLModel 
- **Lý do lựa chọn:**
  - Là sự kết hợp sức mạnh của cấu trúc logic `SQLAlchemy` với tính tinh giản chuẩn Pythonic của `Pydantic`. Tiết kiệm tối đa thời gian viết boilerplate code (không cần định nghĩa model Database và model Validation Pydantic độc lập 2 lần).

### 2.4 Caching, Session & Queue: Redis
- **Lý do lựa chọn:**
  - **Task Queue Broker:** Xử lý file scan và AI Classification/Extraction đều là những tác vụ nặng không thể đáp ứng Real-time ngay lập tức. Redis (kết hợp với Celery/Background Tasks) có nhiệm vụ queue các pipeline xử lý AI này.
  - **Caching:** Đóng vai trò làm bộ đệm RAM cực nhanh cho các thông tin tần suất truy cập cao (Static metadata, mapping khoa/phòng ban).

---

## 3. Lựa chọn Công nghệ Frontend Web App

### 3.1 User Interface: Next.js (React 18+)
- **Lý do lựa chọn:**
  - **Server-Side Rendering (SSR) & Performance:** Hỗ trợ load ứng dụng nhanh, tối ưu App Router giúp triển khai cấu trúc nested-layout linh hoạt (vừa có dashboard cho sinh viên, vừa có portal làm việc cho nhân viên).
  - Tích hợp bảo mật Auth tốt (như `next-auth`).
  - Hệ sinh thái UI library phong phú (MUI, TailwindCSS, Shadcn, hoặc AntDesign) giúp build dashboard quản trị nhanh gọn và nhất quán trên cả PC lẫn Mobile.

---

## 4. Trí Tuệ Nhân Tạo (AI & Core Intelligence)

### 4.1 Orchestration & Workflow: LangChain (Python)
- **Lý do lựa chọn:**
  - Là framework điều phối chuẩn mực. Giúp modulize các prompt phức tạp thông qua các `PromptTemplate` có cấu trúc. Phân luồng suy luận cho AI thay vì gọi request nguyên khối.
  - Sẵn sàng mở rộng thành RAG (Retrieval-Augmented Generation) nếu sau này cần cung cấp context sổ tay nhà trường cho LLM khi duyệt đơn.

### 4.2 Document Processing (OCR Engine): Tesseract OCR / Google Cloud Vision API
- **Lý do lựa chọn:**
  - **Tesseract (Mã nguồn mở):** Giải pháp miễn phí trong giai đoạn đầu hoặc cho những loại văn bản sạch sẽ, chữ in.
  - **Google Cloud Vision (Enterprise):** Giải pháp back-up với độ chính xác cao nhất nhì thị trường cho các dữ liệu văn bản khó hơn. Được sử dụng như bước pre-processing tiền xử lý.

### 4.3 Cognitive Engine (LLM): OpenAI API (GPT-4o / GPT-4 Vision)
- **Lý do lựa chọn:**
  - Bộ não phân tích cuối cùng. Khả năng "Vision" nhận ảnh trực tiếp, đọc form điền tay, phát hiện cấu trúc nội dung, nhận dạng đánh dấu tích "checkbox" nhanh chóng.
  - Năng lực phân loại (Multi-label Classification) và bóc tách thực thể (Entity Extraction) theo định dạng JSON với độ chính xác cực cao, cung cấp kết quả đáng cậy để Auto-route đơn vị xử lý.

---

## 5. Deployment & Vận hành (DevOps)

### 5.1 Docker & Docker Compose
- **Lý do:** Toàn bộ ứng dụng (Next.js, FastAPI, Redis, Postgres) được container hóa tách biệt qua **Docker** nhằm đảm bảo tính đồng nhất giữa môi trường dev (Local) và production (Server).
- **CI/CD:** Sử dụng GitHub Actions/Gitlab CI nhằm tự động chạy test coverage, build ảnh Docker, format code (Ruff/Black) trước khi deploy lên máy chủ thực tế.

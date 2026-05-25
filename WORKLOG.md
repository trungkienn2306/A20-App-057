# Worklog

Ghi lại các quyết định kỹ thuật, phân công, và brainstorming của nhóm.

> Cập nhật **bất cứ khi nào** nhóm ra quyết định kỹ thuật quan trọng hoặc thay đổi hướng đi.


## Quyết định kỹ thuật & Phân công thực tế

### [ADR-1] Chọn chủ đề: AI Academic Document Workflow — 04/04/2026

**Bối cảnh:** Nhóm cần chốt chủ đề trong tuần 1. Đã brainstorm 10+ ý tưởng ở nhiều lĩnh vực khác nhau (EdTech, HealthTech, GovTech, Fintech).

**Các lựa chọn đã xem xét:**
- Đặt phòng & cơ sở vật chất - Smart Campus Booking.
- Flashcard Thông minh.  
- Chuyển đổi tín chỉ
- **Xử lý đơn từ tự động tại trường đại học** ✅
- Search Engine

**Quyết định:** Chọn hệ thống xử lý đơn từ tự động vì: pain point rõ ràng và đo lường được (5000+ đơn/kỳ, 20% sai khoa, 3 ngày/đơn), kết hợp được nhiều kỹ thuật AI thực tế (OCR, Classification, Extraction), phạm vi vừa đủ để build, có thể demo trực quan.

**Hệ quả:** Cần xử lý OCR tiếng Việt — độ chính xác phụ thuộc vào chất lượng ảnh đầu vào.

---

### [ADR-2] Kiến trúc phân công: Module-Based (Cắt dọc) — 06/04/2026

**Bối cảnh:** Team 3 người, cần phân công để làm song song, tránh conflict và thời gian chờ đợi.

**Các lựa chọn đã xem xét:**
- **Cắt ngang (Frontend/Backend):** 1 người FE, 1 người BE, 1 người AI — rủi ro FE chờ BE xong API
- **Cắt dọc (Module-Based):** Mỗi người sở hữu 1 domain end-to-end — tự chủ hơn, ít conflict hơn ✅

**Quyết định:** Module-based. Ba domain: (1) Student Portal & Auth & Core Identity, (2) Staff Dashboard & Routing Engine & Admin, (3) AI Pipeline & Background Workers.

**Hệ quả:** Mỗi thành viên cần có kiến thức fullstack cơ bản. Cần API Spec hoàn chỉnh trước khi code để các module có thể dùng mock data làm song song.

---

### [ADR-3] Tech Stack — 04/04/2026

**Bối cảnh:** Chọn công nghệ phù hợp với timeline ngắn (3 tuần), team có background Python.

**Quyết định:**
- **Backend:** FastAPI (Python) — async-first, tự sinh OpenAPI docs, team quen Python
- **Database:** PostgreSQL + JSONB — relational cho cấu trúc cố định, JSONB cho `extracted_data` linh hoạt theo loại đơn
- **Cache/Queue:** Redis — task queue cho Celery workers (AI pipeline), caching
- **AI:** LangChain + GPT-4o + Pydantic structured output
- **Frontend:** Next.js + Tailwind CSS + shadcn/ui
- **Infrastructure:** Docker Compose, MinIO (S3-compatible), GitHub Actions CI/CD

**Hệ quả:** Môi trường AI nặng — tách riêng service `ai-workers` để không làm phình container backend chính.

**Hệ quả:** Môi trường AI nặng — tách riêng service `ai-workers` để không làm phình container backend chính.

---

### [ADR-4] Thống nhất Backend & Database Schema (Dev1 + Dev2 Merger) — 15/04/2026

**Bối cảnh:** Hai nhánh Dev1 (Auth/Student) và Dev2 (Staff/Admin) phát triển song song, cần gộp lại để tạo hệ thống nhất quán trước khi lên Stage 2.

**Các lựa chọn đã xem xét:**
- Giữ nguyên Integer PKs (đơn giản).
- **Chuyển sang UUID (Standard cho distributed system)**: Tránh lộ số lượng bản ghi, bảo mật hơn. ✅

**Quyết định:** Gộp 2 service thành 1 backend thống nhất. Sử dụng UUID cho toàn bộ Primary Keys. Hiện thực hóa FSM (Finite State Machine) cho vòng đời đơn từ.

**Hệ quả:** Phải viết lại toàn bộ migration và update frontend types.

---

### [ADR-5] Dynamic E-Form & Logic Routing động — 16/04/2026

**Bối cảnh:** Các loại đơn từ có cấu trúc fields khác nhau, không thể code cứng từng form.

**Quyết định:** 
- Frontend dùng **Recursive Renderer** dựa trên JSON metadata từ API.
- Backend hỗ trợ `on_reject` routing linh hoạt: đơn có thể quay lại bước bất kỳ (Student, Staff 1, Staff 2) thay vì chỉ Rejection cứng.

**Hệ quả:** Độ phức tạp FE tăng cao, cần validate Zod động.


### Sprint 1 (Docs & Research) — 02/04 → 12/04/2026

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Brainstorm & chọn chủ đề | Cả nhóm | 05/04 | ✅ Xong |
| Research Brief (AI20K-013) | Cả nhóm | 06/04 | ✅ Xong |
| PRD — Product Requirements Document | Cả nhóm | 08/04 | ✅ Xong |
| Tech Stack decision | Cả nhóm | 08/04 | ✅ Xong |
| Database Schema (PostgreSQL) | Cả nhóm | 10/04 | ✅ Xong |
| API Specifications (OpenAPI 3.0) | Cả nhóm | 11/04 | ✅ Xong |
| Team Task Assignment (WBS) | Cả nhóm | 12/04 | ✅ Xong |

---

### Sprint 2 (Build — Foundation, Core Workflow & MVP) — 13/04 → 19/04/2026

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Dựng nền tảng Phase 0: backend skeleton FastAPI, frontend skeleton Next.js 15, Alembic async migration, Docker + MinIO + env chuẩn hóa | Nguyễn Huy Tú | 13/04 | ✅ Xong |
| Hoàn thiện Auth Phase 1: user model, security utilities, JWT/RBAC, brute-force protection Redis và test auth | Nguyễn Huy Tú | 13/04 | ✅ Xong |
| Xây Document Phase 2: schema/model/migration, upload/list/detail API, MinIO storage, Redis queue và ownership guard | Nguyễn Huy Tú | 13/04 | ✅ Xong |
| Xây Student Portal Phase 3-4: login, student pages, design system, dynamic e-form renderer, validation utility và test frontend | Nguyễn Huy Tú | 14/04 | ✅ Xong |
| Hoàn thiện student registration, upload & tracking flow; sửa implicit commit, JWT secret, file-size validation và CORS/dev scripts | Nguyễn Huy Tú | 14/04 | ✅ Xong |
| Merge Dev1 + Dev2 backend thành hệ thống thống nhất với UUID PKs, FSM và admin APIs | Nông Trung Kiên | 15/04 | ✅ Xong |
| Xây dynamic e-form thực tế: API-driven renderer, form builder, on_reject routing preview, resubmit flow, admin user CRUD và notification bell | Nông Trung Kiên | 16/04 | ✅ Xong |
| Bổ sung validation/guard nghiệp vụ: auth_guard, enforce_document_access, dept_id validation, form validator, workflow action enforcement | Nông Trung Kiên | 16/04 | ✅ Xong |
| Đồng bộ API contracts fullstack, sửa service URLs, upload flow, endpoint guards và lỗi tích hợp frontend/backend | Nông Trung Kiên | 16/04 | ✅ Xong |
| Dựng AI pipeline ban đầu: setup hook log, kiến trúc worker, preprocess scan/crop, OCR và LLM evidence check | Trần Ngọc Huy | 19/04 | ✅ Xong |
| Hoàn thiện notification backend Phase 2-3, presigned URL file access, file upload support trong e-form và tối ưu N+1 queries | Nguyễn Huy Tú | 18/04 | ✅ Xong |
| Cập nhật schema thông báo và thiết kế chatbot/agentic flow để chuẩn bị giai đoạn tích hợp AI chat | Nguyễn Huy Tú | 19/04 | ✅ Xong |

---

### Sprint 3 (Integration, AI Chatbot & Service Expansion) — 20/04 → 26/04/2026

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Hoàn thiện file viewing qua MinIO/public endpoint, CORS và download fallback; vá iframe sandbox an toàn | Nông Trung Kiên | 20/04 | ✅ Xong |
| Xây integration layer với mock adapters SIS/HRM/SMS, enrich dữ liệu submit và StudentSISPanel; bổ sung test integration | Nông Trung Kiên | 21/04 | ✅ Xong |
| Nâng cấp e-form hỗ trợ multi-file upload end-to-end, builder schema allow_multiple, attachment viewer và regression tests | Nông Trung Kiên | 22/04 | ✅ Xong |
| Chuyển AI pipeline từ OCR cũ sang VLLM/Gemini Vision flow, thêm image-to-markdown, verify file và sample test documents | Trần Ngọc Huy | 22/04 | ✅ Xong |
| Bổ sung sample file management cho admin, yêu cầu scan upload theo doc type và hoàn thiện Celery pipeline trên Windows | Trần Ngọc Huy | 24/04 | ✅ Xong |
| Xây admin/staff chatbot: core agent, security layer, read tools, WebSocket streaming, conversation memory và chat widget | Nguyễn Huy Tú | 24/04 | ✅ Xong |
| Xây student chatbot: agent core, prompts, memory, SQL guard, HITL form tool, REST/WebSocket router và student chat page | Nguyễn Huy Tú | 24/04 | ✅ Xong |
| Cải tiến student portal UI: documents list/detail, upload page, e-form progress, search/filter và academic visual redesign | Nguyễn Huy Tú | 24/04 | ✅ Xong |
| Hardening chatbot và agent runtime: session lifecycle, conflict handling, token checks, file validation, background tasks, rate limiting và test coverage 83% | Nguyễn Huy Tú | 25/04 | ✅ Xong |
| Tăng role-based filtering cho staff/approver documents, direct form request handling và form schema delivery cho document types | Nguyễn Huy Tú | 25/04 | ✅ Xong |
| Tài liệu hóa incident chain/triage checklist cho chatbot và chuẩn bị production-readiness cho ai-worker/.venv | Nông Trung Kiên + Nguyễn Huy Tú | 25/04 | ✅ Xong |
| Refactor AI worker agents theo role-based configurations và tracing để sẵn sàng mở rộng nhiều agent | Nguyễn Huy Tú | 26/04 | ✅ Xong |

---

### [ADR-6] Chatbot Router tách timeout acquire/invoke + cancel deterministic — 30/04/2026

**Bối cảnh:** Review PR #28 phát hiện rủi ro khi timeout bọc chung semaphore + `_invoke_agent`, có thể tạo ambiguity về lifecycle khi pipeline bị quá tải.

**Các lựa chọn đã xem xét:**
- Giữ timeout bọc chung như cũ: ít code hơn nhưng khó chứng minh cleanup an toàn.
- **Tách 2 pha timeout và quản lý invoke task tường minh**: acquire timeout riêng, invoke timeout riêng + cancel/await rõ ràng. ✅

**Quyết định:** Áp dụng helper pipeline chung cho admin REST/WS:
- acquire semaphore với timeout riêng => trả về `busy`
- invoke task với timeout riêng => `cancel()` + await cleanup trước khi tiếp tục

**Hệ quả:** Tăng độ rõ ràng vận hành và testability cho timeout path; thêm regression test cho invoke-timeout cancellation.

---

### [ADR-7] Memory write lock fail-fast bằng FOR UPDATE NOWAIT — 30/04/2026

**Bối cảnh:** `FOR UPDATE` hiện tại không gây deadlock rõ ràng nhưng vẫn có lock wait khi burst write nền.

**Các lựa chọn đã xem xét:**
- Giữ `FOR UPDATE` + retry hiện tại.
- **Đổi sang `FOR UPDATE NOWAIT` + giữ retry/backoff** để fail-fast và phục hồi nhanh. ✅

**Quyết định:** Đổi lock trong student/admin memory writer sang `NOWAIT`.

**Hệ quả:** Giảm lock-wait pressure dưới tải cao; có thể phát sinh retry nhiều hơn nhưng vẫn trong kiểm soát nhờ backoff.

---

### Sprint 4 (Chatbot Stabilization, UI Polish & Runtime Hardening) — 27/04 → 03/05/2026

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Tăng tracing Langfuse cho agent operations để quan sát chatbot/runtime tốt hơn | Nguyễn Huy Tú | 27/04 | ✅ Xong |
| Thêm callback endpoint nội bộ, dispatch Celery task sau upload và propagate accepted flag xuyên suốt AI pipeline | Trần Ngọc Huy | 28/04 | ✅ Xong |
| Bổ sung durable memory và checkpointer integration cho agents; cải thiện WebSocket handling và quản lý tài nguyên document processing | Nguyễn Huy Tú | 28/04 | ✅ Xong |
| Vá các lỗi review/security/runtime của PR chatbot (lifecycle, redis reuse, student_id, API key validation, routing cleanup) | Nông Trung Kiên + Nguyễn Huy Tú | 29/04 | ✅ Xong |
| Nâng cấp OCR/VLM pipeline, sample document viewer, presigned URL inline viewing và bảo đảm sinh `ai_analysis` ổn định | Trần Ngọc Huy | 29/04 | ✅ Xong |
| Chuẩn hóa route chatbot theo role (`/student-chat`, `/admin-chat`) và cải thiện error UX frontend | Nông Trung Kiên | 30/04 | ✅ Xong |
| Fix chuỗi lỗi 401/404/503 chatbot bằng harden auth WebSocket, JWT startup safety, chat persistence và ổn định runtime non-student | Nông Trung Kiên | 30/04 | ✅ Xong |
| Fix student widget kẹt trạng thái streaming và harden concurrency cho pipeline/chat write locking | Nông Trung Kiên | 30/04 | ✅ Xong |
| Harden admin pipeline bằng acquire/invoke timeout tách riêng, explicit cancellation và semaphore fail-fast theo review PR #28 | Nông Trung Kiên | 30/04 | ✅ Xong |
| Harden memory lock bằng `FOR UPDATE NOWAIT` và refresh incident checklist cho multi-role chat routes | Nông Trung Kiên | 30/04 | ✅ Xong |
| Polish UI dashboard/documents: bỏ glassmorphism dư thừa, bỏ scroll ngang từng dòng, sửa fixed-width columns, dùng design tokens và cải thiện a11y | Trần Ngọc Huy | 01/05 | ✅ Xong |
| Cải thiện status display, session ownership validation, Langfuse v3 integration, serialized DB writes và timeout handling cho chatbot runtime | Nguyễn Huy Tú | 03/05 | ✅ Xong |
| Harden student agent pipeline timeouts, session/write handling và hoàn thiện clause verification cho write tools | Nguyễn Huy Tú | 03/05 | ✅ Xong |

---

### [ADR-8] Tách verify pipeline tài liệu sang luồng so khớp file trực tiếp + worker riêng — 16/05/2026

**Bối cảnh:** Chức năng AI verify tài liệu cần chạy ổn định end-to-end trong môi trường production, nhưng pipeline cũ còn phụ thuộc nhiều bước thủ công và khó scale khi tải tăng.

**Các lựa chọn đã xem xét:**
- Giữ verify flow đồng bộ trong service hiện tại: đơn giản hơn nhưng dễ nghẽn request và khó tách tài nguyên.
- **Tách verify flow sang worker/background pipeline, so khớp file trực tiếp và triển khai bằng service riêng**. ✅

**Quyết định:** Chuyển verify pipeline sang cơ chế so sánh file trực tiếp, wire sample-file verification end-to-end và bổ sung service `ai-worker-celery` cho document verification.

**Hệ quả:** Hệ thống production rõ ràng hơn về trách nhiệm xử lý nền, nhưng yêu cầu cấu hình compose/deploy và theo dõi queue kỹ hơn.

---

### [ADR-9] Siết guardrails chatbot theo domain học vụ và chống prompt injection — 16/05/2026

**Bối cảnh:** Cả student chat và admin chat đều có nguy cơ trả lời lệch phạm vi nghiệp vụ hoặc bị kéo sang yêu cầu prompt injection / off-topic khi demo và khi dùng thật.

**Các lựa chọn đã xem xét:**
- Giữ prompt mềm và xử lý bằng hướng dẫn hệ thống: nhanh nhưng khó kiểm soát hành vi biên.
- **Thêm input guardrails rõ ràng ở router/agent, giới hạn theo domain học vụ**. ✅

**Quyết định:**
- Student chat chỉ hỗ trợ chủ đề liên quan workflow đơn từ học vụ và tăng guardrails cho academic queries.
- Admin chat chặn off-topic/prompt injection và buộc câu trả lời bám theo dữ liệu/tool của hệ thống.

**Hệ quả:** Chatbot an toàn và nhất quán hơn, nhưng cần test hồi quy nhiều hơn cho các câu hỏi biên và cập nhật docs/prompt thường xuyên.

---

### [ADR-10] Ưu tiên quan sát được hệ thống AI qua tracing, rate-limit feedback và quản lý tài nguyên pipeline — 17/05/2026

**Bối cảnh:** Khi chatbot và AI workflow bắt đầu chạy gần production, nhóm cần nhìn rõ đường đi request, nguyên nhân retry, và trạng thái nghẽn tài nguyên để debug nhanh hơn.

**Các lựa chọn đã xem xét:**
- Chỉ log lỗi cơ bản: ít công sức nhưng khó truy vết hành vi runtime.
- **Bổ sung tracing Langfuse, retry controls, retry window và cơ chế quản lý tài nguyên pipeline**. ✅

**Quyết định:** Tăng tracing cho student/admin flows, hiển thị retry window khi bị rate-limit, thêm selective chat retry controls và cơ chế quản lý tài nguyên/distributed lock cho pipeline AI.

**Hệ quả:** Việc vận hành và điều tra lỗi dễ hơn đáng kể, đổi lại logic runtime phức tạp hơn và cần thêm test cho concurrency/rate-limit path.

---

### Sprint 5 (AI Workflow, Deploy & Production Hardening) — 01/05 → 17/05/2026

| Task | Người làm | Deadline | Trạng thái |
|---|---|---|---|
| Cải thiện UI staff dashboard, bỏ scroll ngang từng dòng và sửa AI result box | Trần Ngọc Huy | 01/05 | ✅ Xong |
| Xây workspace finetune LLM, dữ liệu đánh giá RAG và terminal demo cho chatbot | Trần Ngọc Huy | 15/05 | ✅ Xong |
| Hoàn thiện verify pipeline: sample-file verification end-to-end, direct file comparison, cập nhật local run guide | Trần Ngọc Huy | 16/05 | ✅ Xong |
| Bổ sung corpus biểu mẫu/PDF, inferred JSON schema, metadata extract và dọn tooling crawl nội bộ | Nông Trung Kiên | 05/05 | ✅ Xong |
| Sửa crawl data web và hoàn thiện dữ liệu nền cho AI worker | Nông Trung Kiên | 05/05 | ✅ Xong |
| Merge/đồng bộ các nhánh tính năng RAG, improve-project và agent fix vào luồng dev | Nông Trung Kiên | 14/05 | ✅ Xong |
| Nâng cấp RAG pipeline: ingest Neo4j, batching extraction, graph retrieval, rerank và telemetry chi phí/model | Nguyễn Huy Tú | 10/05 | ✅ Xong |
| Harden chatbot runtime: session ownership, timeout pipeline, Langfuse v3, Redis audit logging và metadata cache | Nguyễn Huy Tú | 15/05 | ✅ Xong |
| Cải thiện admin agent: streaming, progress message, schema guard, xác thực role/department và grounding theo tool | Nguyễn Huy Tú | 15/05 | ✅ Xong |
| Thiết lập production topology: Docker images, compose production, MinIO bootstrap, backup dry-run và Cloudflare-aware deployment docs | Nguyễn Huy Tú | 16/05 | ✅ Xong |
| Bổ sung student/admin chat API cho production config và service `ai-worker-celery` cho document verification | Nguyễn Huy Tú | 17/05 | ✅ Xong |
| Siết guardrails cho student/admin chat, tracing Langfuse, retry controls, rate-limit retry window và OCR retry handling | Nguyễn Huy Tú | 17/05 | ✅ Xong |
| Sửa workflow nghiệp vụ: reject pending AI documents, admin user role stats, backlog stats tool và render danh sách tài liệu dạng bảng | Nguyễn Huy Tú | 17/05 | ✅ Xong |
| Cập nhật README, deployment docs, student/admin agent docs và hướng dẫn triển khai để bám trạng thái hệ thống mới | Nguyễn Huy Tú | 17/05 | ✅ Xong |

---

### Brainstorm: Chọn chủ đề dự án — 02/04/2026

**Câu hỏi:** Chủ đề nào vừa có pain point thực tế, vừa showcase được kỹ thuật AI, vừa build được trong 3 tuần?

**Công cụ AI đã dùng:** ChatGPT, Gemini, Claude (brainstorm), Perplexity (khảo sát thực tế)

**Các ý tưởng:**
- **Ý tưởng 1 (Huy Tú):**  — Đặt phòng & cơ sở vật chất, Chuyển đổi tín chỉ.
- **Ý tưởng 2 (Trung Kiên):** Đặt phòng & cơ sở vật chất, Flashcard Thông minh.
- **Ý tưởng 3 (Ngọc Huy):** Hệ thống xử lý đơn từ tự động, Search Engine -  Pain point rõ, kỹ thuật phong phú.

**Kết luận:** Chọn ý tưởng xử lý đơn từ. Dùng Perplexity khảo sát. Problem statement rõ ràng, giải pháp AI có giá trị thực sự.

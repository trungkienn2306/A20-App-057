# Tài liệu kiến trúc

## Tổng quan hệ thống

Repository là monorepo cho nền tảng workflow hồ sơ học vụ, gồm ba ứng dụng runtime và hạ tầng dùng chung. Production hiện chạy tại https://a20-app-057.io.vn/.

```mermaid
flowchart LR
    User[User: Student / Staff / Approver / Admin] --> Frontend[Next.js Frontend]
    Frontend --> Backend[Backend/API: FastAPI]
    Frontend --> AIWorker[AI Worker API]
    Backend --> Database[(PostgreSQL Database)]
    Backend --> Storage[(MinIO/S3 File Storage)]
    Backend --> Cache[(Redis Cache/Queue)]
    Cache --> AICelery[AI Worker Celery]
    AIWorker --> Database
    AIWorker --> Cache
    AIWorker --> Graph[(Neo4j RAG Graph)]
    AIWorker --> LLM[AI Agent / LLM]
    AIWorker --> External[External Services: Jina / LLM APIs]
    AICelery --> Backend
    AICelery --> Storage
    AICelery --> LLM
```

Luồng dữ liệu chính:

1. User thao tác trên giao diện theo vai trò tại frontend.
2. Frontend gọi Backend/API để đăng nhập, nộp hồ sơ, xét duyệt, quản trị và nhận thông báo.
3. Backend lưu dữ liệu nghiệp vụ trong PostgreSQL, file trong MinIO/S3 và trạng thái runtime trong Redis.
4. AI Worker xử lý chatbot, RAG và job verify tài liệu; kết quả AI được callback về backend để cập nhật hồ sơ.
5. External services như LLM provider và Jina hỗ trợ sinh câu trả lời, verify tài liệu và rerank kết quả RAG.

## Ứng dụng

| Path | Runtime | Trách nhiệm |
|---|---|---|
| `apps/frontend` | Next.js 15, React 19, TypeScript | UI theo vai trò cho student, staff, approver, admin và chat widgets. |
| `apps/backend` | FastAPI, SQLModel, async SQLAlchemy | Auth, workflow hồ sơ, admin CRUD, notifications, storage, integrations. |
| `apps/ai-worker` | FastAPI, LangChain/LangGraph-style agents, Neo4j RAG | Student/admin chat agent, RAG retrieval, ingestion, OCR/scanning worker stubs. |
| `packages/*` | Package stubs | Migrations, generated OpenAPI, shared schema placeholders. |

## Kiến trúc frontend

### Nhóm route

| Route | Mục đích |
|---|---|
| `/login` | Form đăng nhập và redirect theo vai trò. |
| `/student/documents` | Danh sách hồ sơ sinh viên, filter, thống kê trạng thái. |
| `/student/documents/[id]` | Chi tiết hồ sơ, trạng thái, AI analysis, routing history, CTA nộp lại. |
| `/student/upload` | Luồng upload file. |
| `/student/e-forms/[docTypeId]` | Nộp/nộp lại e-form động. |
| `/student/chatbot` | Trang chatbot sinh viên với WebSocket streaming và form action. |
| `/staff/dashboard` | Queue phòng/khoa nhóm theo loại hồ sơ. |
| `/staff/documents/[id]` | Workspace xét duyệt và workflow actions. |
| `/staff/review` | Lịch sử/audit hồ sơ đã xử lý. |
| `/admin/dashboard` | Thống kê hệ thống và quản lý user nhanh. |
| `/admin/users` | CRUD user và quản lý trạng thái/vai trò. |
| `/admin/departments` | CRUD phòng ban. |
| `/admin/document-types` | CRUD loại hồ sơ, workflow builder, form builder entry. |
| `/admin/document-types/[id]/form-builder` | Editor schema động và preview. |

### State và API frontend

- Auth context lưu trong `sessionStorage`.
- `apiClient` tự thêm `Authorization` và `X-Request-ID`, refresh token khi `401`, xoá auth khi refresh thất bại.
- React Query quản lý server state thông qua `QueryProvider` ở root, nơi gom chính sách retry/stale-time và toast.
- Zustand quản lý admin chat state, gồm vòng đời session, streaming updates, retry state và payload chờ xác nhận.
- Các màn upload và e-form động dùng chung `normalizeFieldsFromDocType()` và `buildZodSchema()` để hỗ trợ cả `form_schema` mới lẫn `required_fields` legacy trên cùng một luồng validate.
- Chat widget ưu tiên WebSocket và có REST fallback ở nơi đã triển khai.
- Root layout compose `QueryProvider`, route transition indicator và global chat button ở app shell.

### Design patterns đang áp dụng

| Pattern | Vị trí | Cách áp dụng |
|---|---|---|
| Application factory | `apps/backend/app/main.py`, `apps/ai-worker/src/main.py` | Cả hai service FastAPI bootstrap middleware, route, lifecycle hook và health/readiness check qua `create_app()`. |
| Provider composition | `apps/frontend/src/app/layout.tsx`, `apps/frontend/src/providers/QueryProvider.tsx` | Root layout của frontend compose shared providers, route-transition UX và nút chat toàn cục ngay ở app shell. |
| Layered service architecture | `apps/backend/app/api/v1`, `app/services`, `app/integrations`, `app/middleware` | Route giữ mỏng, còn service, adapter và middleware xử lý workflow, storage, tích hợp và cross-cutting concern. |
| Adapter + cache-aside integration | `apps/backend/app/integrations/factory.py`, `app/integrations/service.py` | Tích hợp SIS/HRM/SMS được chọn qua adapter và bọc bởi orchestration cache-aside dùng Redis. |
| Client service boundary | `apps/frontend/src/services/*`, `apps/frontend/src/lib/api-client.ts` | Component UI gọi typed service modules thay vì nhúng chi tiết HTTP trực tiếp trong page/component. |
| Human-in-the-loop confirmation | `apps/ai-worker/src/agents/admin_agent/router.py`, `apps/frontend/src/services/adminChat.ts`, `apps/frontend/src/store/adminChatStore.ts` | Write action của admin dừng ở `confirmation_payload` và chỉ resume qua confirm API chuyên dụng hoặc WebSocket confirmation frame. |
| Async worker split | `apps/backend/app/services/queue_service.py`, `apps/ai-worker/src/main.py` | Backend enqueue document/sample jobs vào Redis, còn AI Worker API phục vụ chat/RAG và Celery worker tiêu thụ background jobs có side effect. |
| Shared dynamic form validation | `apps/frontend/src/lib/form-schema.ts`, `apps/backend/app/services/form_validator_service.py` | Định nghĩa form động được validate ở cả UI lẫn backend boundary thay vì tin payload do client gửi lên. |

## Kiến trúc backend

### Các lớp

| Layer | Path | Trách nhiệm |
|---|---|---|
| API routes | `app/api/v1` | HTTP handler mỏng, dependency injection, map status. |
| Schemas | `app/schemas` | DTO request/response bằng Pydantic. |
| Services | `app/services` | Business rules, workflow, storage, notifications, auth guards. |
| Models | `app/models` | SQLModel database models. |
| Integrations | `app/integrations` | Boundary adapter SIS/HRM/SMS và cache-aside orchestration. |
| Core | `app/core` | Config, DB, security, logging. |
| Middleware | `app/middleware` | Correlation ID và global error handling. |

### Luồng backend

#### Đăng nhập

1. Frontend gửi credentials tới `/api/v1/auth/login`.
2. `auth_service` kiểm tra password và trạng thái user.
3. Backend trả access/refresh token và role context.
4. Frontend lưu token trong `sessionStorage` và redirect theo vai trò.

#### Sinh viên upload file

1. Sinh viên chọn loại hồ sơ và file.
2. Frontend gửi multipart payload tới `/api/v1/documents/upload`.
3. Backend validate loại hồ sơ và ràng buộc file.
4. Storage service upload lên S3/MinIO.
5. Backend tạo row `documents` với trạng thái workflow và SLA ban đầu.
6. Nếu loại hồ sơ có file mẫu, backend dispatch AI verification với key file upload và file mẫu.
7. Nếu chưa có file mẫu sẵn sàng, backend lưu hồ sơ ở trạng thái `PENDING_REVIEW_MANUAL` để staff xử lý thủ công.
8. AI worker preprocess cả file upload và file mẫu, đối chiếu trực tiếp bằng vision model, rồi cập nhật analysis qua internal callback.

#### Sinh viên nộp e-form

1. Frontend load schema từ `/api/v1/documents/e-form/schema/{doc_type_id}` hoặc chi tiết document type.
2. Form được render động và validate client-side.
3. Frontend gửi `multipart/form-data` tới `/api/v1/documents/e-form`; field schema `FILE_UPLOAD` dùng part tên `file__{field_id}`.
4. Backend chỉ lưu URL file-field sau khi upload file multipart, bỏ qua URL file do client tự gửi trong JSON `form_data`, validate required fields và tạo/cập nhật document record.

#### Staff xét duyệt

1. Staff dashboard gọi `/api/v1/documents/grouped`.
2. Staff claim hồ sơ để lấy lock xét duyệt.
3. Staff mở detail và thực hiện workflow action.
4. `fsm_service` validate state/action, ghi row `approvals` bất biến, cập nhật status/step/department của document và gửi notification.

## Kiến trúc AI worker

Luồng verify tài liệu hiện tại preprocess cả tài liệu upload và tài liệu mẫu (PDF/ảnh), sau đó gửi các trang ảnh sang OpenAI `gpt-5` để so khớp biểu mẫu và mức độ đầy đủ. Worker không còn phụ thuộc vào sample markdown để ra quyết định duyệt.

### Student agent

- Mount tại `/api/v1/student-chat`.
- Yêu cầu JWT role student.
- Dùng read tool tham số hoá và scope theo `student_id`.
- Có thể yêu cầu hiển thị form qua human-in-the-loop form action.
- Lưu session/message vào bảng chat PostgreSQL và hỗ trợ WebSocket streaming.

### Admin/staff agent

- Mount tại `/api/v1/admin-chat`.
- Yêu cầu role staff/approver/admin.
- Staff/approver chạy qua shared admin-agent factory với read tools đã scope theo phòng/khoa cho queue, chi tiết hồ sơ, workload, SLA và search; department scope được bind phía server.
- Admin có thêm generic SQL read tools và write tool để quản lý phòng ban, loại hồ sơ, workflow và role.
- Write action cần xác nhận trước khi thực thi.

### RAG service

- Mount dưới prefix `/api/v1/rag`; query endpoint là `POST /query`.
- Embed query, hybrid retrieval trên Neo4j chunks, có thể retrieve graph evidence, rerank bằng Jina, pack context và sinh câu trả lời tiếng Việt có citation.
- Dùng text evidence và graph evidence như hai lane riêng trước khi answer generation.

## Data stores

| Store | Dùng bởi | Mục đích |
|---|---|---|
| PostgreSQL | Backend, AI worker | Users, departments, document types, documents, approvals, notifications, chat sessions/messages/audit logs. |
| Redis | Backend/AI worker | Rate limiting, cache, runtime coordination. |
| MinIO/S3 | Backend | File upload, sample documents, presigned URLs. |
| Neo4j | AI worker RAG | Chunks, embeddings, entities, relationships, graph evidence. |

## Kiến trúc bảo mật

- Validate JWT secret và chặn config production không an toàn.
- Dependency role bảo vệ API admin/staff/student.
- `auth_guard` tập trung kiểm tra quyền truy cập hồ sơ và workflow action.
- Student agent dùng SQL tham số hoá và row filter theo student.
- Admin write tool validate allowed fields và dùng bound parameters.
- Internal callback dùng backend API key header.
- Frontend lưu auth trong `sessionStorage` và xử lý unauthorized event toàn cục.

## Observability

- Backend thêm correlation ID và logging middleware.
- RAG dùng trace span cho embed, hybrid search, rerank, context packing và answer generation.
- RAG metadata gồm retrieval count, rerank status, graph status và metadata model/cost khi cấu hình.

## Dependency triển khai

| Dependency | Local default |
|---|---|
| PostgreSQL | Docker Compose PostgreSQL 15. |
| Redis | Docker Compose Redis 7. |
| MinIO | Docker Compose S3-compatible storage. |
| Neo4j | Cần cho RAG retrieval/indexing. |
| LLM provider | Cấu hình bằng `ANSWER_*`, `INGEST_*` hoặc `LLM_*`. |
| Jina rerank | Tùy chọn; skip/degrade khi thiếu key hoặc lỗi network. |

## Khoảng trống kiến trúc hiện tại

- Một số admin frontend route dựa vào backend authorization; không phải layout nào cũng có client-side role guard.
- Schema definition và router response field của chat agent cần đồng bộ.
- Graph evidence của RAG chưa được expose thành API citation độc lập.

# Kế hoạch triển khai chi tiết cho Developer 1

## Dự án AI20K-013: Academic Document Workflow

## 1. Tổng quan nhiệm vụ

Developer 1 phụ trách mảng lõi định danh người dùng và cổng sinh viên trong giai đoạn MVP của hệ thống AI20K-013. Phạm vi công việc bao gồm thiết kế bảng `users`, xây dựng cơ chế xác thực và phân quyền JWT + RBAC, triển khai API upload hồ sơ số hóa, và phát triển giao diện Next.js cho Student Portal cùng hệ thống E-Form động.

Mục tiêu của kế hoạch này là chia nhỏ công việc thành các phase có thể triển khai độc lập, có tiêu chí nghiệm thu rõ ràng, đồng thời làm rõ các phụ thuộc với Developer 2 và Developer 3 để giảm rủi ro tích hợp.

---

## 2. Phạm vi trách nhiệm của Developer 1

### MVP Phase

- Thiết kế và khởi tạo bảng `users`
- Xây dựng API đăng nhập `/api/v1/auth/login`
- Cấp phát JWT Access Token và Refresh Token
- Xây dựng RBAC cho các nhóm quyền `STUDENT`, `STAFF`, `APPROVER`, `ADMIN`
- Xây dựng API `/api/v1/documents/upload`
- Tích hợp lưu file lên MinIO
- Tạo record hồ sơ trạng thái `PENDING_AI`
- Gửi job vào Redis Queue cho worker AI
- Xây dựng Student Portal trên Next.js:
  - Danh sách đơn đã nộp
  - Màn hình theo dõi timeline trạng thái
- Xây dựng E-Form điện tử với conditional logic theo loại đơn

### Future Phase

- PWA / Offline Mode (N06)
- Push Notification & Email
- Feedback System (N07)
- E-Signature (N04)

---

## 3. Yêu cầu và giả định chính

### Requirements đã restate

- Hệ thống backend dùng FastAPI + SQLModel + SQLAlchemy
- Database là PostgreSQL 15, có Redis 7 để hỗ trợ queue và cache
- Frontend dùng Next.js
- Upload tài liệu phải hỗ trợ `multipart/form-data`
- Tài liệu tải lên được lưu ở MinIO
- Sau khi upload thành công phải tạo document record với trạng thái ban đầu `PENDING_AI`
- Phải có cơ chế bất đồng bộ qua Redis/Celery
- Auth dùng JWT access/refresh token
- RBAC phải bảo vệ endpoint theo vai trò và phạm vi dữ liệu
- Sinh viên chỉ xem được đơn của chính mình
- Student portal cần thể hiện được tiến trình xử lý theo thời gian
- E-Form cần hỗ trợ logic điều kiện dựa trên loại đơn

### Assumptions

- Cấu trúc monorepo hiện tại sẽ tiếp tục được dùng:
  - `apps/backend`
  - `apps/frontend`
  - `apps/ai-worker`
- Dev 2 sẽ chịu trách nhiệm chính với các bảng: `departments`, `document_types`, `documents`, `approvals`
- Dev 3 sẽ triển khai worker AI tiêu thụ job từ Redis
- Team sẽ dùng Alembic cho toàn bộ thay đổi schema
- API prefix chuẩn sẽ là `/api/v1/...`

---

## 4. Phân tích rủi ro và dependencies

### 4.1 Dependencies với Developer 2

**Phụ thuộc dữ liệu:**

- `users.dept_id` là foreign key tới bảng `departments`
- API upload của Dev 1 cần tạo record vào bảng `documents` do Dev 2 chịu trách nhiệm schema
- Student portal cần dữ liệu từ `GET /api/v1/documents` và `GET /api/v1/documents/{document_id}`
- E-Form cần metadata từ `document_types.required_fields` và `workflow_steps`

**Phụ thuộc nghiệp vụ:**

- Cần thống nhất enum trạng thái document: `PENDING_AI`, `PENDING_REVIEW_MANUAL`, `ROUTED_STEP_X`, `PROCESSING_CLAIMED`, `APPROVED_FINAL`, `REJECTED`, `NEEDS_UPDATE`
- Cần thống nhất cấu trúc response cho timeline và workflow progress
- Cần thống nhất ownership endpoint giữa upload, list documents, document detail
- Cần thống nhất validation logic về `dept_id`, `current_dept_id`, ownership và cross-department guard

**Rủi ro:**

- Dev 1 không thể hoàn tất migration `users` nếu FK `departments` chưa rõ kiểu dữ liệu
- Upload API không thể hoàn tất end-to-end nếu schema `documents` chưa chốt
- Frontend Student Portal có thể bị block nếu API contract chưa thống nhất

### 4.2 Dependencies với Developer 3

**Phụ thuộc kỹ thuật:**

- Upload API cần biết payload queue gửi gì cho worker
- Cần thống nhất contract job queue: `document_id`, `file_url`, `student_id`, `doc_type_id` nullable, `uploaded_by`
- Cần thống nhất cách worker cập nhật lại document sau OCR/AI

**Rủi ro:**

- Nếu queue contract không rõ, backend upload và worker sẽ tích hợp sai
- Nếu worker trả kết quả theo format không thống nhất, UI timeline/tracking sẽ khó hiển thị đúng trạng thái

### 4.3 Dependencies với hạ tầng chung

- Docker Compose cho PostgreSQL + Redis + MinIO cần sẵn sàng từ Phase 0
- Cần biến môi trường nhất quán cho: database, redis, jwt secret, s3/minio endpoint/bucket/keys
- Nếu thiếu seed data cho `departments` hoặc `document_types`, test end-to-end sẽ bị chậm

---

## 5. Kiến trúc và File Structure

### Backend

```
apps/backend/
├── app/
│   ├── main.py                          # Đăng ký router auth, documents, health
│   ├── core/
│   │   ├── db.py                        # Kết nối database và session
│   │   ├── config.py                    # Cấu hình env cho DB, JWT, Redis, S3
│   │   └── security.py                  # Hash password, create/verify JWT
│   ├── api/
│   │   ├── dependencies/
│   │   │   └── auth.py                  # Current user, role guard, ownership guard
│   │   └── v1/endpoints/
│   │       ├── auth.py                  # Login, refresh
│   │       └── documents.py             # Upload và API student-facing
│   ├── models/
│   │   └── user.py                      # SQLModel bảng users
│   ├── schemas/
│   │   ├── auth.py                      # Request/response auth
│   │   └── document.py                  # Request/response upload và timeline
│   └── services/
│       ├── auth_service.py              # Verify user, issue tokens
│       ├── storage_service.py           # Upload file lên S3/MinIO
│       ├── queue_service.py             # Đẩy message vào Redis/Celery
│       └── redis_rate_limit.py          # Chống brute-force
└── alembic/versions/                    # Migrations
```

### Frontend

```
apps/frontend/src/
├── app/
│   ├── login/page.tsx
│   └── student/
│       ├── documents/
│       │   ├── page.tsx                 # Danh sách hồ sơ
│       │   └── [id]/page.tsx            # Chi tiết + timeline
│       ├── upload/page.tsx              # Upload hồ sơ
│       └── e-forms/[docTypeId]/page.tsx # E-Form động
├── components/
│   ├── auth/LoginForm.tsx
│   ├── student/
│   │   ├── DocumentList.tsx
│   │   ├── DocumentStatusCard.tsx
│   │   ├── TimelineStepper.tsx
│   │   ├── RoutingHistoryList.tsx
│   │   └── DocumentUploadForm.tsx
│   └── forms/
│       ├── DynamicEForm.tsx
│       └── ConditionalFieldRenderer.tsx
├── services/
│   ├── auth.ts
│   └── documents.ts
└── shared/
    └── form-validation.ts
```

---

## 6. Kế hoạch triển khai theo Phase

---

## Phase 0: Setup & Infrastructure

**Mục tiêu:** Thiết lập môi trường chạy local ổn định cho backend, frontend, database, redis và object storage.


| Task                                   | Files liên quan                              | Complexity | Dependencies              |
| -------------------------------------- | -------------------------------------------- | ---------- | ------------------------- |
| Chuẩn hóa config env backend           | `app/core/config.py`, `app/core/db.py`       | Medium     | Docker services hoạt động |
| Hoàn thiện Docker local stack          | `docker-compose.yml`                         | Medium     | Dev 2 (phối hợp)          |
| Thiết lập Alembic migration foundation | `alembic.ini`, `alembic/env.py`              | Medium     | Dev 2 (thống nhất naming) |
| Chuẩn hóa skeleton frontend            | `package.json`, `src/services/api-client.ts` | Low        | Không                     |


**Acceptance criteria Phase 0:**

- PostgreSQL, Redis, MinIO chạy đồng thời local
- Backend đọc được env và khởi động thành công
- Alembic hoạt động và có thể tạo/apply migration
- Frontend chạy local và gọi được API health check

---

## Phase 1: Database & Auth

**Mục tiêu:** Xây dựng nền tảng định danh người dùng với bảng `users`, đăng nhập JWT và RBAC đủ dùng cho MVP.

### Task 1.1: Thiết kế SQLModel cho `users`

- **Files:** `apps/backend/app/models/user.py`
- **Công việc:** Tạo model User với đầy đủ columns, unique/index, nullable FK
- **Complexity:** Medium
- **Dependencies:** Dev 2 chốt kiểu PK của `departments.id`
- **Acceptance criteria:** ORM model phản ánh đúng schema, có index/unique cần thiết

### Task 1.2: Tạo Alembic migration cho bảng `users`

- **Files:** `alembic/versions/<revision>_create_users_table.py`
- **Công việc:** Migration đầy đủ unique constraint, index, FK
- **Complexity:** Medium
- **Dependencies:** Task 1.1, Dev 2 chốt kiểu PK của `departments`
- **Acceptance criteria:** Migration apply/rollback thành công

### Task 1.3: Xây dựng security utilities

- **Files:** `apps/backend/app/core/security.py`
- **Công việc:** Hash password (bcrypt), create/verify JWT, token expiry config
- **Complexity:** High
- **Dependencies:** Phase 0 config hoàn tất
- **Acceptance criteria:** JWT payload chứa `id`, `role`, `dept_id`; access/refresh có expiry riêng

### Task 1.4: Xây dựng auth schemas

- **Files:** `apps/backend/app/schemas/auth.py`
- **Công việc:** `LoginRequest`, `TokenResponse`, `RefreshTokenRequest`, error schemas
- **Complexity:** Low
- **Dependencies:** Task 1.3
- **Acceptance criteria:** Swagger/OpenAPI hiển thị đúng schema

### Task 1.5: Xây dựng auth service

- **Files:** `apps/backend/app/services/auth_service.py`
- **Công việc:** Query user, verify password, issue token response
- **Complexity:** Medium
- **Dependencies:** Task 1.1, 1.3
- **Acceptance criteria:** Service tách biệt khỏi route, dễ unit test

### Task 1.6: Triển khai API `/api/v1/auth/login`

- **Files:** `apps/backend/app/api/v1/endpoints/auth.py`
- **Công việc:** Endpoint login, trả access/refresh token, HTTP 401 chuẩn
- **Complexity:** Medium
- **Dependencies:** Task 1.4, 1.5
- **Acceptance criteria:** Login thành công; sai thông tin trả lỗi chuẩn

### Task 1.7: Triển khai API `/api/v1/auth/refresh`

- **Files:** `apps/backend/app/api/v1/endpoints/auth.py`
- **Công việc:** Nhận refresh token, verify, issue access token mới
- **Complexity:** Medium
- **Dependencies:** Task 1.3
- **Acceptance criteria:** Refresh hoạt động; token không hợp lệ trả 401

### Task 1.8: Xây dựng dependency RBAC và current user

- **Files:** `apps/backend/app/api/dependencies/auth.py`
- **Công việc:** `getCurrentUser`, `requireRoles`, `requireStudentOwnership`, `requireDepartmentScope`
- **Complexity:** High
- **Dependencies:** Task 1.3; Dev 2 thống nhất cách lưu `current_dept_id`
- **Acceptance criteria:** Student không xem được tài nguyên người khác; staff không chéo department; admin full access

### Task 1.9: Tích hợp chặn brute-force bằng Redis

- **Files:** `apps/backend/app/services/redis_rate_limit.py`
- **Công việc:** Đếm login sai, khoá tạm 15 phút sau 5 lần thất bại
- **Complexity:** High
- **Dependencies:** Redis từ Phase 0
- **Acceptance criteria:** Sau 5 lần sai liên tiếp bị chặn tạm; không lộ thông tin nhạy cảm

**Acceptance criteria Phase 1:**

- Bảng `users` được migrate thành công
- Login/refresh hoạt động đúng contract
- JWT payload đủ thông tin phân quyền
- RBAC bảo vệ endpoint đúng vai trò
- Có chống brute-force cơ bản
- Tài liệu API auth sẵn sàng review với Dev 2

---

## Phase 2: Document Upload API

**Mục tiêu:** Xây dựng luồng tiếp nhận hồ sơ đầu vào từ sinh viên, lưu file lên object storage, tạo record document và gửi job sang hệ thống xử lý bất đồng bộ.

### Task 2.1: Thống nhất API contract upload với Dev 2 và Dev 3

- **Files:** `docs/04-api/01-api-specs.md`
- **Công việc:** Chốt request fields, response format, queue payload contract
- **Complexity:** Medium
- **Dependencies:** Dev 2, Dev 3
- **Acceptance criteria:** Contract được cả 3 bên đồng thuận, không còn mơ hồ về field/enum

### Task 2.2: Tạo schema request/response cho upload

- **Files:** `apps/backend/app/schemas/document.py`
- **Công việc:** Response model `202 Accepted`, error cases chuẩn RFC 7807
- **Complexity:** Low
- **Dependencies:** Task 2.1
- **Acceptance criteria:** Swagger thể hiện rõ response upload

### Task 2.3: Xây dựng storage service cho MinIO

- **Files:** `apps/backend/app/services/storage_service.py`
- **Công việc:** Upload file lên bucket, chuẩn hóa object key, validate content type, giới hạn dung lượng
- **Complexity:** High
- **Dependencies:** Phase 0 storage env
- **Acceptance criteria:** Chỉ nhận `pdf`, `jpeg`, `jpg`, `png`; file > 10MB bị từ chối; trả về `file_url`

### Task 2.4: Xây dựng queue service cho Redis/Celery

- **Files:** `apps/backend/app/services/queue_service.py`
- **Công việc:** Đóng gói payload job, publish vào Redis/Celery queue, xử lý retry/log
- **Complexity:** Medium
- **Dependencies:** Dev 3 chốt contract queue
- **Acceptance criteria:** Sau upload thành công có message trên queue; nếu queue lỗi document không bị mồ côi

### Task 2.5: Triển khai endpoint `/api/v1/documents/upload`

- **Files:** `apps/backend/app/api/v1/endpoints/documents.py`
- **Công việc:** Auth bắt buộc, nhận multipart, validate, upload, tạo DB record `PENDING_AI`, enqueue
- **Complexity:** High
- **Dependencies:** Task 2.2, 2.3, 2.4; Dev 2 cung cấp schema `documents`
- **Acceptance criteria:** Upload hợp lệ trả `202`; DB record `PENDING_AI`; queue nhận job; lỗi trả mã đúng

### Task 2.6: Triển khai API student-facing list và detail

- **Files:** `apps/backend/app/api/v1/endpoints/documents.py`
- **Công việc:** `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, giới hạn theo ownership, trả `workflow_progress`, `routing_history`
- **Complexity:** High
- **Dependencies:** Dev 2 chịu trách nhiệm data source
- **Acceptance criteria:** Student chỉ thấy đơn của mình; detail đủ dữ liệu cho timeline UI

**Acceptance criteria Phase 2:**

- Sinh viên upload hồ sơ thành công
- File lưu trên S3/MinIO
- Record document tạo với trạng thái `PENDING_AI`
- Job được gửi sang queue
- Student APIs đủ dữ liệu để build dashboard và timeline

---

## Phase 3: Frontend - Student Portal

**Mục tiêu:** Xây dựng giao diện phía sinh viên để đăng nhập, xem danh sách hồ sơ và theo dõi trạng thái xử lý.

### Task 3.1: Xây dựng trang đăng nhập

- **Files:** `src/app/login/page.tsx`, `src/components/auth/LoginForm.tsx`, `src/services/auth.ts`
- **Công việc:** Form email/password, gọi API login, lưu token, redirect theo role
- **Complexity:** Medium
- **Dependencies:** Phase 1 auth API
- **Acceptance criteria:** User login được và vào đúng khu vực; xử lý lỗi rõ ràng

### Task 3.2: Xây dựng service gọi API documents

- **Files:** `src/services/documents.ts`
- **Công việc:** `fetchMyDocuments`, `fetchDocumentDetail`, `uploadDocument`, `pollDocumentDetail`
- **Complexity:** Low
- **Dependencies:** Phase 2 APIs
- **Acceptance criteria:** Service tách biệt, dễ mock/test

### Task 3.3: Màn hình danh sách đơn đã nộp

- **Files:** `src/app/student/documents/page.tsx`, `src/components/student/DocumentList.tsx`, `src/components/student/DocumentStatusCard.tsx`
- **Công việc:** List card hồ sơ, status badge màu, loading/skeleton/empty state
- **Complexity:** Medium
- **Dependencies:** Task 3.2, Phase 2 list API
- **Acceptance criteria:** Hiển thị đúng dữ liệu của user; đủ empty/loading state

### Task 3.4: Màn hình chi tiết hồ sơ + Timeline Stepper

- **Files:** `src/app/student/documents/[id]/page.tsx`, `src/components/student/TimelineStepper.tsx`, `src/components/student/RoutingHistoryList.tsx`
- **Công việc:** Timeline dọc, bước hiện tại/tổng bước, routing history, polling mỗi 15 giây
- **Complexity:** Medium
- **Dependencies:** Task 3.2, Phase 2 detail API
- **Acceptance criteria:** Timeline phản ánh đúng `workflow_progress`; cập nhật qua polling; có skeleton

### Task 3.5: Giao diện upload hồ sơ

- **Files:** `src/app/student/upload/page.tsx`, `src/components/student/DocumentUploadForm.tsx`
- **Công việc:** Chọn file, chọn loại đơn, submit multipart, redirect sang tracking sau nhận `document_id`
- **Complexity:** Medium
- **Dependencies:** Phase 2 upload API
- **Acceptance criteria:** Upload thành công và redirect đúng; báo lỗi rõ khi file sai định dạng/dung lượng

**Acceptance criteria Phase 3:**

- Sinh viên đăng nhập được
- Sinh viên xem được danh sách đơn đã nộp
- Sinh viên xem được timeline trạng thái
- Sinh viên upload được hồ sơ từ UI
- Loading/error/empty state đầy đủ

---

## Phase 4: E-Form System

**Mục tiêu:** Phát triển màn hình nhập liệu điện tử với conditional logic theo từng loại đơn.

### Task 4.1: Thống nhất metadata form với Dev 2

- **Files:** `docs/04-api/01-api-specs.md` + tài liệu bổ sung
- **Công việc:** Chốt format `required_fields`, conditional logic schema (field type, validation rules, visibleWhen, requiredWhen, option source)
- **Complexity:** High
- **Dependencies:** Dev 2 (owner của `document_types`)
- **Acceptance criteria:** Schema metadata rõ ràng cho frontend render động

### Task 4.2: Xây dựng Dynamic E-Form renderer

- **Files:** `src/components/forms/DynamicEForm.tsx`, `src/components/forms/ConditionalFieldRenderer.tsx`
- **Công việc:** Render field theo metadata, hỗ trợ text/textarea/select/date/checkbox/number, conditional show/hide
- **Complexity:** High
- **Dependencies:** Task 4.1
- **Acceptance criteria:** Cùng component render được nhiều loại form; conditional fields hoạt động đúng

### Task 4.3: Tạo trang E-Form theo loại đơn

- **Files:** `src/app/student/e-forms/[docTypeId]/page.tsx`
- **Công việc:** Load metadata loại đơn, render form động, submit payload lên backend
- **Complexity:** Medium
- **Dependencies:** Task 4.2, API metadata và submit tương ứng
- **Acceptance criteria:** Sinh viên mở được form đúng loại đơn; form validate phía client trước submit

### Task 4.4: Validation layer cho E-Form

- **Files:** `src/shared/form-validation.ts`
- **Công việc:** Validate required, validate theo kiểu dữ liệu, validate theo điều kiện
- **Complexity:** Medium
- **Dependencies:** Task 4.2
- **Acceptance criteria:** Người dùng nhận được lỗi cụ thể tại từng field; không submit dữ liệu thiếu

### Task 4.5: Backend contract cho submit e-form

- **Files:** `apps/backend/app/api/v1/endpoints/documents.py`, `app/schemas/document.py`
- **Công việc:** Đề xuất endpoint submit, lưu structured data, tương thích với workflow document hiện tại
- **Complexity:** High
- **Dependencies:** Dev 2 chốt cách lưu với bảng `documents`
- **Acceptance criteria:** Contract submit rõ ràng; không phá vỡ upload flow hiện tại

**Acceptance criteria Phase 4:**

- Render form động theo loại đơn hoạt động
- Conditional logic hoạt động đúng
- Validation đầy đủ phía client
- Có hướng tích hợp backend rõ ràng

---

## Phase 5: Future-Ready Features

**Mục tiêu:** Chuẩn bị kiến trúc để tính năng giai đoạn sau có thể thêm vào mà không phải refactor lớn.


| Task                         | Công việc                                                                  | Complexity |
| ---------------------------- | -------------------------------------------------------------------------- | ---------- |
| Nền tảng PWA / Offline Mode  | Đánh giá plugin, xác định scope cache và sync strategy                     | Medium     |
| Event model cho notification | Xác định domain events: uploaded, ai_completed, routed, approved, rejected | Medium     |
| Cấu trúc feedback system     | Mapping trạng thái hoàn tất → khảo sát                                     | Low        |
| Đường hướng e-signature      | Điểm tích hợp sau `APPROVED_FINAL`, nơi lưu PDF và chữ ký                  | Medium     |


**Acceptance criteria Phase 5:**

- Có checklist kỹ thuật cho future features
- MVP không phát sinh technical debt khiến khó mở rộng

---

## 7. Collaboration Checkpoints với Developer 2


| Checkpoint | Thời điểm                             | Nội dung cần chốt                                                                                                  | Deliverable                                |
| ---------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------ | ------------------------------------------ |
| **CP1**    | Trước migration đầu tiên              | Kiểu PK `departments.id`; naming convention bảng, enum, timestamp                                                  | Quy ước schema chung                       |
| **CP2**    | Trước khi chốt RBAC                   | JWT payload fields; cách kiểm tra cross-department guard                                                           | Contract security dùng chung               |
| **CP3**    | Trước khi code upload API             | Schema bảng `documents`; ownership endpoint; response format                                                       | API spec upload ký nhận nội bộ             |
| **CP4**    | Trước khi làm Student Portal timeline | Response `GET /api/v1/documents`, `GET /api/v1/documents/{id}`; structure `workflow_progress` và `routing_history` | Frontend mock data và API contract ổn định |
| **CP5**    | Trước khi làm E-Form động             | Format `document_types.required_fields`; conditional logic schema                                                  | Metadata schema đủ để render tự động       |
| **CP6**    | Trước integration test E2E            | Chạy thử luồng: login → upload → polling → detail timeline                                                         | Danh sách bug/blocker tích hợp             |


---

## 8. Chiến lược kiểm thử

### Unit Tests

**Backend:**

- `apps/backend/tests/test_security.py`
- `apps/backend/tests/test_auth_service.py`
- `apps/backend/tests/test_rbac_dependencies.py`
- `apps/backend/tests/test_storage_service.py`
- `apps/backend/tests/test_queue_service.py`

**Frontend:**

- `src/components/student/__tests__/TimelineStepper.test.tsx`
- `src/components/forms/__tests__/DynamicEForm.test.tsx`

### Integration Tests

- Login flow backend
- Refresh token flow
- Upload endpoint với file hợp lệ / không hợp lệ
- Upload + create document record + enqueue job
- Student chỉ xem được hồ sơ của mình
- Staff bị chặn truy cập chéo department

### E2E Tests

- Sinh viên đăng nhập và xem dashboard
- Sinh viên upload tài liệu và được chuyển sang màn tracking
- Sinh viên mở chi tiết hồ sơ và thấy timeline
- Sinh viên điền E-Form động theo loại đơn

### Coverage target

- Tối thiểu 80% cho các module mới: auth, security, upload flow, dynamic form rendering

---

## 9. Rủi ro chính và phương án giảm thiểu


| Rủi ro                                     | Mức độ | Tác động                                 | Mitigation                                                        |
| ------------------------------------------ | ------ | ---------------------------------------- | ----------------------------------------------------------------- |
| FK `dept_id` chưa chốt                     | High   | Block migration `users`                  | Chốt với Dev 2 trước; nếu cần tách migration 2 bước               |
| Schema `documents` thay đổi trong lúc code | High   | Upload API và frontend timeline bị block | API First + mock response để frontend làm song song               |
| S3/MinIO không ổn định local               | Medium | Upload test chậm                         | Ưu tiên MinIO local; tách storage service dễ thay thế             |
| Queue contract không thống nhất với Dev 3  | High   | Worker không xử lý được job              | Viết tài liệu payload job sớm; test publish/consume trước         |
| Conditional form metadata quá mơ hồ        | High   | Frontend dynamic form khó hoàn thiện     | Chốt schema tối thiểu cho MVP; giới hạn 1-2 loại form mẫu trước   |
| Token storage frontend chưa thống nhất     | Medium | Ảnh hưởng bảo mật                        | Ưu tiên cookie HTTP-only; ghi rõ giải pháp tạm và kế hoạch harden |


---

## 10. Thứ tự triển khai khuyến nghị

```
Phase 0 → Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5
  ↑            ↑         ↑         ↑
Setup      Auth+DB   Upload    Portal
                     API
```

Thứ tự này:

- Chốt nền tảng trước
- Cho phép backend auth hoạt động sớm
- Mở luồng end-to-end upload sớm nhất
- Cho phép frontend làm song song với API contract đã freeze
- Không block future features

---

## 11. Success Criteria (Definition of Done)

- Docker local stack chạy ổn định (PostgreSQL, Redis, MinIO)
- Alembic migration cho `users` apply thành công
- API `/api/v1/auth/login` hoạt động đúng contract
- API refresh token hoạt động
- RBAC chặn đúng truy cập sai vai trò / sai phạm vi
- API `/api/v1/documents/upload` nhận multipart/form-data và trả `202 Accepted`
- File lưu lên S3/MinIO thành công
- Document record tạo với trạng thái `PENDING_AI`
- Queue nhận được job cho worker AI
- Student portal hiển thị danh sách hồ sơ đã nộp
- Student portal hiển thị timeline/tracking gần real-time
- E-Form động render đúng theo metadata tối thiểu
- Các collaboration checkpoints với Dev 2 được thực hiện đúng thời điểm
- Test coverage cho phần việc mới đạt tối thiểu 80%

---

## 12. Tài liệu tham chiếu


| Tài liệu                   | Đường dẫn                                        |
| -------------------------- | ------------------------------------------------ |
| Database Schema            | `docs/03-database/01-database-schema.md`         |
| Database Setup Guide       | `docs/03-database/02-database-setup-guide.md`    |
| API Specs                  | `docs/04-api/01-api-specs.md`                    |
| Team Task Assignment (WBS) | `docs/08-team-assign/02-team-task-assignment.md` |



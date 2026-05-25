# E2E Test Report

Ngày test: 2026-04-14

Phạm vi: kiểm tra các tính năng trong `docs/dev1-plan/implementation-plan.md` theo hướng end-to-end, ưu tiên chạy thật trên local stack và xác nhận bằng Playwright MCP khi có thể.

## Môi trường test

- Docker services đã chạy và healthy:
  - PostgreSQL 15
  - Redis 7
  - MinIO
- Backend chạy bằng `apps/backend/.venv` trên `http://127.0.0.1:8000`
- Frontend chạy bằng `npm run dev` trên `http://127.0.0.1:3000`
- Tài khoản test đã seed:
  - `student.e2e@example.com / Password123!`
  - `student.other@example.com / Password123!`

## Tóm tắt kết quả

- Pass:
  - Docker stack local
  - Backend health check
  - Swagger UI
  - Login API
  - Refresh token API
  - Brute-force lockout
  - Upload validation với file sai định dạng
  - Upload validation với file quá 10MB
  - Ownership guard cho document detail
- Fail:
  - Happy path upload document
- Blocked:
  - Toàn bộ frontend UI flow do frontend build lỗi ngay từ `/login`
  - Dashboard/timeline UI
  - Upload UI flow
  - E-Form UI flow

## Kết quả chi tiết

| Hạng mục | Kỳ vọng | Kết quả |
|---|---|---|
| Phase 0 - PostgreSQL / Redis / MinIO | Stack local chạy ổn định | Pass. Cả 3 container đều `healthy`. |
| Phase 0 - Backend startup | Backend khởi động và trả health check | Pass. `GET /api/health` trả `200` với body `{\"status\":\"ok\",\"environment\":\"development\"}`. |
| Phase 0 - Frontend startup | Frontend mở được trang login/dashboard | Fail. Frontend process khởi động nhưng request `/login` trả `500`. Playwright xác nhận lỗi build trên trình duyệt. |
| Phase 1 - Login | Đăng nhập sinh viên thành công | Pass. `POST /api/v1/auth/login` trả `200`, có `access_token`, `refresh_token`, `expires_in`. |
| Phase 1 - Refresh token | Refresh access token hoạt động | Pass. `POST /api/v1/auth/refresh` trả `200`. |
| Phase 1 - Brute-force | Sau nhiều lần sai bị khóa tạm thời | Pass. 5 lần đầu trả `401`, lần thứ 6 trả `429`. |
| Phase 2 - Upload invalid type | File sai định dạng bị từ chối | Pass. Upload `text/plain` trả `422`. |
| Phase 2 - Upload > 10MB | File vượt giới hạn bị từ chối | Pass. Upload PDF > 10MB trả `413`. |
| Phase 2 - Upload happy path | Upload hợp lệ trả `202`, tạo document record, đẩy queue | Fail. Upload PDF hợp lệ trả `500`. Không có document record và queue length vẫn bằng `0`. |
| Phase 2 - Student list API | Sinh viên lấy được danh sách hồ sơ của mình | Pass ở mức API khi seed document thủ công. `GET /api/v1/documents/` trả `200` và body là mảng document. |
| Phase 2 - Student detail API | Sinh viên lấy được chi tiết hồ sơ của mình | Pass ở mức API khi seed document thủ công. `GET /api/v1/documents/1` trả `200`. |
| Phase 2 - Ownership guard | Sinh viên khác không xem được hồ sơ của người khác | Pass. `GET /api/v1/documents/1` bằng user khác trả `403`. |
| Phase 3 - Login UI | Mở và thao tác được trang login | Blocked. Playwright vào `http://127.0.0.1:3000/login` nhưng chỉ thấy Next.js build overlay. |
| Phase 3 - Dashboard UI | Xem danh sách hồ sơ đã nộp | Blocked do frontend build lỗi. |
| Phase 3 - Timeline UI | Xem timeline chi tiết hồ sơ | Blocked do frontend build lỗi. |
| Phase 3 - Upload UI | Upload từ giao diện và redirect sang tracking | Blocked do frontend build lỗi. Ngoài ra backend upload happy path đang fail. |
| Phase 4 - Dynamic E-Form UI | Render và submit form động | Blocked do frontend build lỗi. Chưa thể chạy E2E UI. |

## Bằng chứng chính

### 1. Frontend build lỗi ngay khi mở `/login`

Playwright MCP truy cập `http://127.0.0.1:3000/login` và nhận Next.js overlay `Build Error`.

Lỗi console chính:

`tailwindcss` đang được dùng trực tiếp như PostCSS plugin. Next.js yêu cầu dùng package riêng `@tailwindcss/postcss`.

Hệ quả:

- Không thể mở trang login
- Không thể thực hiện toàn bộ flow UI: login, dashboard, upload, timeline, e-form

Log tham chiếu:

- `F:\A20-App-057\.codex\tmp\frontend.err.log`

### 2. Upload happy path fail ở backend

Upload file PDF hợp lệ gọi đúng endpoint nhưng trả `500 Internal Server Error`.

Root cause từ log backend:

- ORM đang insert `status` dưới kiểu enum PostgreSQL `documentstatus`
- Migration `002_create_documents_table.py` lại tạo cột `documents.status` dưới dạng string thường
- PostgreSQL không có type `documentstatus`, nên insert fail với:
  - `asyncpg.exceptions.UndefinedObjectError: type "documentstatus" does not exist`

Hệ quả:

- API upload không trả `202`
- Không tạo được record document
- Không đẩy được job vào Redis queue

Log tham chiếu:

- `F:\A20-App-057\.codex\tmp\backend.err.log`

### 3. Upload để lại file mồ côi trên MinIO

Mặc dù upload API trả `500`, file vẫn đã được ghi vào MinIO trước khi DB insert fail.

Đã xác nhận tồn tại các object:

- `documents/1/20260414_050524_e0e7f737.pdf`
- `documents/1/20260414_050525_da10c393.pdf`

Hệ quả:

- Có nguy cơ tạo file mồ côi trong object storage
- Kỳ vọng trong plan là tránh record/job mồ côi, nhưng hiện tại lại phát sinh object mồ côi

### 4. Contract backend/frontend chưa khớp

Ngay cả khi frontend build được, vẫn còn lệch contract đáng chú ý giữa code frontend và backend hiện tại:

- Backend list endpoint thực tế là `/api/v1/documents/` và `GET /api/v1/documents` trả `307` redirect.
- Backend list response trả trực tiếp một mảng document.
- Frontend `src/services/documents.ts` lại kỳ vọng response dạng:
  - `{ items, total, page, limit }`
- Backend detail response không có `document_type_name`.
- Frontend `src/app/student/documents/[id]/page.tsx` lại render `document.document_type_name`.
- Backend `WorkflowProgress` có các field:
  - `current_step`
  - `total_steps`
  - `current_status`
  - `current_step_label`
- Frontend lại kỳ vọng:
  - `current_step_name`
  - `steps[]`
- Backend `RoutingHistoryItem` dùng:
  - `step`
  - `status`
  - `handled_by`
  - `note`
  - `timestamp`
- Frontend lại kỳ vọng:
  - `step`
  - `actor`
  - `action`
  - `timestamp`
  - `notes`
- OpenAPI của backend cho upload chỉ nhận field multipart `doc_type_id`.
- Frontend upload service đang gửi `document_type_id`.

### 5. E-Form chưa tích hợp end-to-end

Không tìm thấy backend endpoint thật cho metadata form hay submit E-Form trong OpenAPI hiện tại.

Frontend `src/app/student/e-forms/[docTypeId]/page.tsx` đang dùng mock metadata cứng và có comment:

- `TODO: integrate with upload API when ready`

Kết luận:

- E-Form chưa ở trạng thái end-to-end
- Hiện chỉ là mock flow phía frontend

## Kết luận

Phần backend auth đã chạy được và có thể test thực tế.

Phần frontend chưa thể test end-to-end bằng Playwright vì build lỗi từ lớp CSS/PostCSS ngay khi load app.

Luồng upload tài liệu chưa đạt yêu cầu plan do fail ở backend schema/migration, đồng thời để lại object mồ côi trên MinIO.

Timeline/detail/list mới test được ở mức API sau khi seed document thủ công; chưa thể xem như luồng E2E hoàn chỉnh vì UI đang blocked và contract frontend/backend còn lệch.

E-Form chưa hoàn tất tích hợp end-to-end.

## Artefacts

- Frontend log: `F:\A20-App-057\.codex\tmp\frontend.out.log`
- Frontend error log: `F:\A20-App-057\.codex\tmp\frontend.err.log`
- Backend log: `F:\A20-App-057\.codex\tmp\backend.out.log`
- Backend error log: `F:\A20-App-057\.codex\tmp\backend.err.log`

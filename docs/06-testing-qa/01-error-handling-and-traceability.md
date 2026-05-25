# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Quản Lý Lỗi & Truy Vết Hệ Thống (Error Handling & Traceability)

**Người lập:** AI Software Design Engineer
**Tiêu chuẩn định dạng:** Professional / QA Guideline
**Phạm vi áp dụng:** Front-End (Next.js), Back-End (FastAPI), AI Worker (Celery).

---

## 1. Nguyên Tắc Lõi Định Hướng Chất Lượng (Core Principles)

Để đảm bảo hệ thống vận hành trơn tru ở quy mô Đại học, chúng ta quy định 2 nguyên tắc sinh tử khi xảy ra sự cố (Exception):
1. **Đối với Người Dùng (Sinh viên/Cán bộ):** Lỗi phải được che giấu tính phức tạp kỹ thuật. Không bao giờ xuất hiện `Mã lỗi 500: SQL Constraint Failure` hay `Timeout OpenAI` trên màn hình. Thay vào đó, phải dịch ra ngôn ngữ "Con người" (User-friendly Translation).
2. **Đối với Lập trình viên:** Máy chủ phải lưu vết chính xác vị trí Crash ở đâu, ở dòng Code nào, do người dùng nào đang thao tác. Đạt được qua cơ chế **Correlation ID**.

---

## 2. Chiến Lược Xác Thực Dữ Liệu (Validation Happy Path)

Validate dữ liệu là phòng tuyến đầu tiên. Phải Validation ở cả 3 lớp hệ thống (Defense in Depth).

### 2.1 Tầng Front-End (Zod & React Hook Form)
Chặn ngay lập tức trước khi gói tin bay lên Server để tiết kiệm băng thông.
- **Rules File Upload:** Chỉ chấp nhận `image/png`, `image/jpeg`, `application/pdf`. Dung lượng `< 5MB`. Nếu cố tình giả mạo đuôi file, hệ thống check Magic Byte và xuất cảnh báo: *"Chỉ chấp nhận ảnh chụp hoặc PDF dưới 5MB. Vui lòng kiểm tra lại định dạng file."*
- **Rules Form Bổ sung:** MSSV phải đúng định dạng `^202\d{5}$` (Ví dụ bắt đầu từ 202...). Form bị bỏ trống các trường bắt buộc (mạch logic sao đỏ) -> Nút `Submit` bắt buộc disable (làm mờ).

### 2.2 Tầng Back-End API (Pydantic Validation)
- Backend không tin tưởng Frontend. Khi File truyền tới, kiểm duyệt Magic Byte một lần nữa. Mọi Request Body JSON nếu không khớp `Pydantic Schema` sẽ đá thẳng lỗi `HTTP 422 Unprocessable Entity` trước khi lọt vào Endpoint Logic.

### 2.3 Tầng AI Pipeline Worker (Phòng vệ Ảo giác ĐAI)
- **Halt Rule (Lỗi chữ mờ):** Tesseract OCR trả về chuỗi văn bản quá ngắn (`< 20 character`), Worker ngừng chạy LLM, báo ngay tín hiệu `OCR_FAILED` -> Dịch ra UI: *"Ảnh chụp bị mờ nét hoặc quá khuất sáng, vui lòng chụp rõ ràng trang văn bản."*
- **Security JWT Check:** AI bóc được `extracted_mssv`. Backend sẽ đối soát ngược mã này với `Token MSSV` của sinh viên đang gửi đơn. Nếu 2 mã không giống nhau (Ảo giác, hoặc nộp đơn hộ) -> Đóng băng xử lý, đánh cờ đỏ chờ Review Tay để sinh viên không mạo danh người khác.

---

## 3. Bản Đồ Dịch Lỗi Thân Thiện (Error Response Mapping - RFC 7807)

Mọi Exception bắt được ở Backend/Worker phải đóng gói cấu trúc Response thành JSON chuẩn RFC 7807, trả về Code tùy chỉnh (VD: `AI_API_TIMEOUT`), sau đó lớp Frontend (Next.js) sẽ hứng cấu trúc này và hiển thị Toast Box / Notifications.

| Mã lỗi Hệ Thống (Mã Backend) | Thể loại (HTTP Status) | Thông điệp Dịch ra Giao diện hiển thị (User-friendly Toast) | Phương án Rẽ nhánh luồng (Fallback) |
| :--- | :--- | :--- | :--- |
| `AUTH_INVALID_TOKEN`| 401 Unauthorized | *"Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục."* | Clear Token lưu ở trình duyệt, đá (Redirect) về trang `/login`. |
| `AUTH_FORBIDDEN_ROLE`| 403 Forbidden | *"Bạn không có quyền truy cập vào khu vực hoặc chức năng này."* | Ghi Log cảnh báo (Security Alert) truy cập trái phép. Ẩn nút chức năng. |
| `DOC_NOT_FOUND` | 404 Not Found | *"Không tìm thấy Đơn này. Có thể đơn đã bị thu hồi hoặc đường dẫn không hợp lệ."* | Đưa người dùng quay về trang Danh sách hồ sơ (Dashboard). |
| `DOC_DUPLICATE_SUBMIT` | 409 Conflict | *"Bạn đã nộp một lá đơn tương tự đang chờ xử lý. Vui lòng không nộp trùng lặp."* | Vô hiệu hóa tính năng Upload cho loại đơn cụ thể trong vòng 24h. |
| `SYS_RATE_LIMIT`| 429 Too Many Requests| *"Thao tác quá nhanh. Xin vui lòng đợi 1 phút trước khi thử lại."* | Disable nút bấm tạm thời. Block IP ở cấp Nginx/Gateway. |
| `AI_API_TIMEOUT` | 408 Request Timeout | *"Rất tiếc hệ thống phân tích AI đang bận. Đơn của bạn vẫn đang được ghi nhận."* | Đợi Background Worker retry (Cơ chế Dead Letter Queue kết thúc 3 lượt thì nhả Email bắt nộp lại). |
| `INVALID_IMAGE_OCR`| 422 Unprocessable | *"Ảnh chụp không chứa rõ văn bản, hoặc bị chói sáng. Bạn hãy chụp lại nhé."* | Giao diện mở lại nút Nộp Ảnh. Xóa file Rác trên S3 định kỳ. |
| `DOC_SLA_VIOLATION`| Quy trình ngầm (Event) | (Với Cán bộ) *"Cảnh báo: Hồ sơ MSSV-1234 đã quá hạn giải quyết 4 tiếng. Yêu cầu đốc thúc xử lý ngay."* | Đổi viền Thẻ đơn thành màu Đỏ / Kanban ghim lên Top ưu tiên. |
| `FRAUD_EVIDENCE_DETECTED` | 403 Forbidden | *"Hệ thống không thể tiếp nhận minh chứng rách, tẩy xóa hoặc chỉnh sửa bằng phần mềm."* | Hệ thống đóng băng chức năng nộp bù của Student này 24h. Log gửi Giám thị. |
| `SYS_DATABASE_DOWN` | 503 Backend Service | *"Hệ thống đang bảo trì dịch vụ do lượng truy cập lớn. Vui lòng thử lại sau ít phút."* | Gửi SMS/Slack Alert tới điện thoại của Kỹ sư Backend cấp cứu ngay. |

---

## 4. Đặc Tả Truy Vết Cấp Độ Kỹ Sư (Traceability Matrix)

Hệ thống của chúng ta là Kiến trúc Không đồng bộ (Front-End gọi Back-End, Back-end gọi Redis, Redis gọi Celery Worker). Nếu vỡ đường ống, Kỹ sư sẽ không biết đơn vị nào làm vỡ. Vì vậy ta áp dụng thiết kế **Correlation ID (x-request-id)**.

### 4.1 Luồng tuần hoàn x-request-id
1. **Sinh Viên Gửi Đơn:** Trình duyệt (Axios/Fetch) tự sinh một chuỗi UUID (`req-1a2b3c4d...`) và gắn vào Header `x-request-id`.
2. **FastAPI Gateway nhận:** Lấy `req-1a2b3c4d` từ Request. Khi in dòng log `INFO: User uploaded file`, phải có `[req-1a2b3c4d]` bay kèm.
3. **Task Queue đẩy đi:** Backend khi đẩy Job xử lý ảnh vào Redis Queue, ghim chặt tham số `request_id="req-1a2b3c4d"` vào trong Payload Payload JSON.
4. **Celery Worker nhận Job:** Khi worker tiếp nhận file và bắt đầu xử lý Model OpenAI, ghi Log Python dạng: `logger.info("[req-1a2b3c4d] Call GPT-4o Vision API... ")`.
5. **Worker Exception:** Chẳng may OpenAI sập. Catcher in ra: `logger.error("[req-1a2b3c4d] Timeout Error Connection Drop")`.

### 4.2 Giám sát sự cố (Monitoring Action)
Khi Đơn được báo lỗi bởi người dùng nộp đơn: *"Anh IT ơi nộp đơn bị lỗi!"* 
Bên Backend lập tức:
- Mở Server Log Monitoring (ELK Stack / CloudWatch).
- Gõ vào thanh tìm kiếm: `"req-1a2b3c4d"` (Mã này Backend đã đính kèm vào Popup Lỗi màn hình Sinh viên để SV copy gửi).
- Kết quả trả lại toàn bộ hành trình sự sống của "Bức ảnh đó" trải dài từ Gateway (thời điểm 8h00p) chui vào Queue (8h01p) và Chết đuối tại Worker LLM (8h02p do API key hết tiền). -> Developer khoanh vùng vấn đề chưa tới **5 phút**.

### 4.3 Cấu trúc Format Code Log Chuẩn Standard
Toàn bộ mã nguồn Python (`/backend` và `/ai-worker`) chỉ cấu hình một Logger theo định dạng thống nhất:
```python
# Format: [LOG_LEVEL] [TIMESTAMP] [MODULE_NAME] [X-REQUEST-ID] - MESSAGE
# VÍ DỤ:
[INFO] [2026-04-09 10:20:00] [FastAPI.DocUpload] [req-1a2b-3c4d] - File uploaded successfully: s3://bucket/docs.png
```

# Tài liệu yêu cầu sản phẩm

## Tên sản phẩm

Nền tảng quản lý quy trình hồ sơ học vụ.

## Tóm tắt

Sản phẩm hỗ trợ nộp hồ sơ học vụ, xét duyệt, phê duyệt, thông báo và trợ lý AI. Sinh viên nộp hồ sơ bằng file scan hoặc e-form động. Cán bộ và người phê duyệt xử lý hồ sơ theo hàng đợi của phòng/khoa. Admin quản lý người dùng, phòng ban, loại hồ sơ, schema biểu mẫu và quy trình. AI worker cung cấp student/admin chat agent và endpoint RAG để trả lời câu hỏi dựa trên tài liệu nội bộ đã index.

## Mục tiêu

| Mục tiêu | Mô tả |
|---|---|
| Số hoá nộp hồ sơ | Thay thế quy trình giấy bằng upload online và e-form. |
| Chuẩn hoá workflow | Cấu hình bước duyệt theo loại hồ sơ, phòng ban, vai trò và SLA. |
| Tăng tốc xét duyệt | Cung cấp hàng đợi nhóm theo loại hồ sơ, claim lock, action workflow và cảnh báo SLA. |
| Tăng minh bạch cho sinh viên | Cho phép sinh viên theo dõi trạng thái, phân tích AI, lịch sử chuyển tuyến và yêu cầu bổ sung. |
| Thêm hỗ trợ AI | Cung cấp chat agent cho sinh viên/admin/staff và RAG trả lời dựa trên tài liệu. |
| Đảm bảo audit | Lưu lịch sử phê duyệt bất biến, lịch sử chat, thông báo và metadata trace khi đã triển khai. |

## Vai trò người dùng

| Vai trò | Nhu cầu chính |
|---|---|
| Student | Nộp hồ sơ, điền e-form, hỏi quy trình, theo dõi trạng thái, nộp lại khi được yêu cầu. |
| Staff | Xử lý hàng đợi phòng/khoa, claim hồ sơ, xem dữ liệu, duyệt/từ chối/yêu cầu bổ sung. |
| Approver | Thực hiện các bước phê duyệt cấp cao theo workflow cấu hình. |
| Admin | Quản lý người dùng, phòng ban, loại hồ sơ, workflow, form schema, sample và thống kê hệ thống. |

## Tính năng chính

### Xác thực và phân quyền

- Đăng ký, đăng nhập bằng email/password.
- JWT access token và refresh token.
- Vai trò: `STUDENT`, `STAFF`, `APPROVER`, `ADMIN`.
- Backend guard bảo vệ quyền truy cập hồ sơ: sinh viên chỉ xem hồ sơ của mình, staff/approver chỉ xử lý đúng phòng/bước, admin có quyền rộng nhất.

### Nộp hồ sơ của sinh viên

- Upload file PDF/JPEG/PNG, giới hạn 10 MB.
- Nộp e-form động theo schema của loại hồ sơ.
- Danh sách hồ sơ có filter trạng thái và tìm kiếm.
- Trang chi tiết hiển thị trạng thái, phân tích AI, lịch sử luân chuyển và CTA nộp lại.

### Quy trình xét duyệt của staff

- Hàng đợi theo phòng/khoa, nhóm theo loại hồ sơ.
- Claim/unclaim để tránh nhiều người cùng xử lý một hồ sơ.
- Action workflow: approve, reject, request revision, verify, transfer khi workflow hỗ trợ.
- Hiển thị lịch sử phê duyệt và timeline.
- Panel tích hợp mock SIS/HRM để xem ngữ cảnh ngoài hệ thống.

### Quản trị

- CRUD phòng ban.
- Tạo/cập nhật người dùng và vô hiệu hoá mềm bằng trạng thái inactive.
- CRUD loại hồ sơ.
- Workflow builder và form builder động.
- Quản lý file mẫu/URL của loại hồ sơ, kèm metadata markdown legacy nếu có.
- Dashboard thống kê.

### Thông báo

- Thông báo cho người dùng về trạng thái hồ sơ và queue.
- Endpoint đánh dấu tất cả là đã đọc.

### AI worker

- Student chatbot hỗ trợ hỏi hồ sơ/quy trình và kích hoạt form.
- Admin/staff chatbot hỗ trợ hỏi queue, workload, SLA và action ghi dữ liệu dành riêng cho admin với xác nhận.
- RAG endpoint trả lời tiếng Việt dựa trên bằng chứng text và graph.

## Yêu cầu chức năng

| Nhóm | Yêu cầu |
|---|---|
| Auth | Người dùng đăng ký, đăng nhập, refresh token và được điều hướng theo vai trò. |
| Documents | Sinh viên upload hoặc nộp e-form gắn với loại hồ sơ đang active. |
| Workflow | Staff/approver chỉ được thao tác trên hồ sơ họ có quyền xử lý. |
| Locking | Mỗi hồ sơ chỉ được một reviewer claim tại một thời điểm. |
| Forms | Admin cấu hình form schema; sinh viên điền form được render động. |
| Storage | File upload và sample dùng S3-compatible storage với presigned URL. |
| Integrations | Mock SIS/HRM cung cấp dữ liệu tham chiếu sinh viên/nhân sự. |
| Chat | Session và message chat được lưu trong các bảng PostgreSQL dành cho chat. |
| RAG | Query được embed, hybrid search, có thể bổ sung graph evidence, rerank, pack context và sinh câu trả lời có citation. |

## Yêu cầu phi chức năng

| Nhóm | Yêu cầu |
|---|---|
| Bảo mật | JWT, role check, row ownership filter, SQL tham số hoá, không hardcode secret. |
| Độ tin cậy | RAG rerank/graph retrieval degrade an toàn; agent pipeline trả lỗi HTTP rõ ràng khi unavailable. |
| Audit | Approval action lưu bất biến; chat history lưu theo session. |
| Quan sát hệ thống | Correlation ID, structured logging, RAG trace span và metadata retrieve/rerank/answer. |
| Bảo trì | Backend phân lớp, frontend route theo vai trò, AI worker riêng, tài liệu tách khỏi source. |

## Chỉ số thành công

- Thời gian từ lúc sinh viên nộp đến lần xét duyệt đầu tiên.
- Tỷ lệ hồ sơ nộp qua e-form.
- Số hồ sơ quá SLA.
- Kích thước queue và tỷ lệ conflict khi claim.
- Tỷ lệ chatbot sinh viên giải quyết được yêu cầu và hoàn tất form-trigger.
- Tỷ lệ câu trả lời RAG có citation và tỷ lệ fallback.

## Hạn chế/rủi ro hiện tại

- Response field của admin/student agent router cần được đối chiếu lại với Pydantic schema trước khi phụ thuộc vào OpenAPI sinh tự động.
- Một số SQL tool của chat agent có giả định tên cột kiểu cũ; cần test integration với schema hiện tại.
- Plan RAG có nhắc RRF fusion, nhưng code hybrid search hiện tại đang merge/dedupe theo best score, chưa phải RRF rõ ràng.
- Graph evidence được đưa vào context cho LLM nhưng chưa trả ra public citations trong API RAG.

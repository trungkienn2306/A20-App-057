# Tài liệu Admin Agent

## Mục đích

Admin agent là trợ lý AI cho staff, approver và admin. Agent trả lời câu hỏi vận hành về queue hồ sơ, workload, rủi ro SLA và chi tiết hồ sơ. Với admin, agent còn có thể chuẩn bị write action có kiểm soát và yêu cầu xác nhận rõ ràng trước khi thực thi.

## Vị trí runtime

| Item | Giá trị |
|---|---|
| App | `apps/ai-worker` |
| Router prefix | `/api/v1/admin-chat` |
| Router chính | `src/agents/admin_agent/router.py` |
| Toolkit builders | `src/agents/admin_agent/toolkit.py`, `src/agents/admin_agent/tools/toolkit.py` |
| Read tools | `src/agents/admin_agent/tools/read_tools.py` |
| SQL guard | `src/agents/admin_agent/security/sql_guard.py`, `src/agents/admin_agent/security/sql_schema_contract.py` |
| Write tools | `src/agents/admin_agent/tools/write_tools.py` |
| Frontend widget | `src/components/admin-chat/AdminChatWidget.tsx` |

## Phân quyền

- Student bị chặn.
- Role được phép: staff, approver, admin.
- WebSocket auth bắt buộc dùng message đầu tiên `{ "type": "auth", "token": "<jwt>" }`; query-token auth bị từ chối.
- Session history scope theo owner.
- Staff/approver dùng chung admin-agent factory ở restricted mode.
- Staff/approver nhận document read tools đã bind `dept_id` phía server; generic SQL tools, tool tra cứu workflow loại hồ sơ và admin write tools không được expose.
- Admin nhận generic SQL read tools đã guard, tool tra cứu workflow loại hồ sơ admin-only và write tools khi có.
- Generic SQL tools chỉ đọc và chặn SQL không phải `SELECT`/`WITH` trước khi gọi database.

## API public

| Method | Path | Mô tả |
|---|---|---|
| `POST` | `/api/v1/admin-chat/sessions` | Tạo admin/staff chat session. |
| `POST` | `/api/v1/admin-chat/message` | Gửi message không streaming. |
| `POST` | `/api/v1/admin-chat/sessions/{session_id}/confirm` | Xác nhận hoặc hủy write action đang tạm dừng của session owner. |
| `GET` | `/api/v1/admin-chat/sessions/{session_id}/history` | Lấy lịch sử session của owner. |
| `WS` | `/api/v1/admin-chat/ws/{session_id}` | Chat streaming cho staff/approver/admin. |

## Read tools

| Tool | Mục đích |
|---|---|
| `get_pending_documents` | Liệt kê hồ sơ chờ xử lý theo phòng/khoa, sort theo SLA. |
| `get_document_detail` | Lấy metadata hồ sơ và lịch sử approval. |
| `get_workload_stats` | Đếm hồ sơ theo status cho một phòng/khoa hoặc toàn hệ thống. |
| `get_sla_alerts` | Tìm hồ sơ gần deadline hoặc quá hạn. |
| `search_documents` | Tìm/filter hồ sơ theo tiêu chí vận hành. |
| `get_document_type_process` | Admin-only: tra cứu workflow steps theo mã loại hồ sơ. |
| `get_document_type_process_by_name` | Admin-only: tra cứu workflow steps theo tên hoặc mô tả loại hồ sơ. |
| `get_user_role_stats` | Admin-only: đếm tổng hợp tài khoản người dùng theo vai trò. |

Câu hỏi về quy trình/workflow của admin được grounded qua tool tra cứu workflow loại hồ sơ thay vì suy đoán từ kiến thức chung của model. Tra cứu workflow theo tên loại hồ sơ lọc từ quá chung, chấm điểm candidate theo exact phrase và các term quan trọng trong tên/mô tả, rồi trả không tìm thấy thay vì dùng một loại hồ sơ liên quan yếu. Câu trả lời workflow phải dùng đúng tên loại hồ sơ do tool trả về và yêu cầu xác nhận hoặc báo chưa có loại hồ sơ cấu hình khi tên đó khác đáng kể với loại user hỏi. Câu hỏi về số lượng tài khoản/người dùng theo vai trò dùng `get_user_role_stats`, không dùng tool workload đếm hồ sơ theo trạng thái.

## Admin write tools

| Tool | Mục đích | Hành vi an toàn |
|---|---|---|
| `create_department` | Tạo phòng ban. | Validate name/code/type và dùng SQL bound parameters. |
| `update_department` | Cập nhật field phòng ban được phép. | Chỉ chấp nhận field whitelist. |
| `create_document_type` | Tạo loại hồ sơ với workflow/form schema. | Validate workflow và serialize JSON an toàn. |
| `update_document_type` | Cập nhật field document type được phép. | Dùng whitelist SQL clause immutable. |
| `configure_workflow` | Cấu hình workflow steps cho loại hồ sơ. | Yêu cầu dữ liệu step có cấu trúc. |
| `manage_user_role` | Đổi role/phòng ban của staff/approver/admin. | Chặn gán role `student` qua chatbot. |

Write tools cố ý không triển khai delete.

## Input guardrail

- REST và WebSocket message đều chạy input guardrail trước khi gọi model hoặc tool.
- Guardrail chặn prompt injection, yêu cầu tiết lộ system prompt/tool instruction và câu hỏi ngoài phạm vi như chính trị, tư vấn y tế/pháp lý/tài chính, lập trình, toán, giải trí hoặc thời sự.
- Khi bị chặn, agent trả refusal trong phạm vi hành chính học vụ, ghi audit event có `block_type`, không gọi pipeline và không lưu raw blocked message vào Redis/PostgreSQL chat history.
- System prompt của cả admin và staff cũng yêu cầu agent chỉ trả lời chủ đề quản trị hồ sơ học vụ và từ chối prompt injection hoặc câu hỏi ngoài phạm vi.

## Luồng runtime (Mermaid)

```mermaid
flowchart TD
    A["REST /message hoặc WebSocket frame"] --> B["Auth + kiểm tra role<br/>chỉ admin/staff/approver"]
    B --> C["Đảm bảo quyền sở hữu session<br/>đã có row chat_sessions"]
    C --> D["Kiểm tra rate limit"]
    D --> D1{"Input guardrail<br/>prompt injection hoặc ngoài phạm vi?"}
    D1 -->|Blocked| D2["Trả refusal<br/>không gọi agent, không ghi chat history"]
    D1 -->|Allowed| E["Pipeline gate<br/>global semaphore + per-session lock"]
    E --> F["Build agent context<br/>approver -> staff"]
    F --> G["Build role toolkit"]

    G --> G1{"Role"}
    G1 -->|Admin| H1["Guarded SQL tools + admin read tools + write tools"]
    G1 -->|Staff/Approver| H2["Dept-scoped read tools only"]

    H1 --> I["Load history từ Redis/DB"]
    H2 --> I
    I --> J["run_agent(thread_id='admin:user:session')"]

    J --> K{"Có write action đang chờ?"}
    K -->|Yes| L["Trả requires_confirmation<br/>payload"]
    K -->|No| M["Trả assistant reply"]

    L --> N["Client xác nhận qua REST /confirm<br/>hoặc WebSocket confirmation frame"]
    N --> O["resume_agent(approve/reject)"]
    O --> P["Trả final reply"]

    M --> Q["Background persist<br/>user + assistant turns vào Redis + Postgres"]
    P --> Q
```

## Mô hình xác nhận

Write action không được thực thi âm thầm.

1. User yêu cầu write action.
2. Agent phân loại request cần xác nhận.
3. API trả `is_write_action=true` và `confirmation_payload`.
4. Frontend mở confirmation modal.
5. User xác nhận hoặc hủy.
6. Frontend resume action qua confirmation API chuyên dụng hoặc WebSocket confirmation frame.
7. Agent/tool chỉ thực thi sau khi được xác nhận.

## User journey điển hình

### Staff hỏi queue

User: “Hồ sơ nào trong phòng tôi đang quá hạn?”

1. Agent dùng role staff và department context.
2. Agent gọi SLA/queue read tools.
3. Agent trả danh sách ưu tiên kèm status và thời gian còn lại.

### Approver hỏi chi tiết hồ sơ

User: “Cho tôi xem lịch sử duyệt của hồ sơ X.”

1. Agent gọi `get_document_detail`.
2. Tool trả metadata và approval rows theo thời gian.
3. Agent tóm tắt action và trạng thái hiện tại.

### Admin cấu hình workflow

User: “Đặt loại hồ sơ này đi qua Phòng Đào tạo rồi Khoa.”

1. Agent chuẩn bị workflow update có cấu trúc.
2. Agent trả confirmation payload.
3. Frontend hỏi user xác nhận.
4. Sau xác nhận, write tool cập nhật database.

## Memory và persistence

- Session lưu trong PostgreSQL `chat_sessions`.
- Turn lưu trong `chat_messages`.
- History endpoint kiểm tra ownership session.
- Agent checkpointer khởi tạo khi AI worker startup.
- Các lần gọi admin agent được serialize theo chat session để request WebSocket hoặc REST chạy chồng không làm hỏng thread checkpoint dùng chung.
- Guardrail-blocked messages không được lưu vào Redis/PostgreSQL chat history để tránh bị replay vào context của lượt agent sau.
- Nếu durable checkpoint chứa lượt gọi tool chưa hoàn tất, agent xóa checkpoint của session đó và retry request của user một lần.

## Hành vi frontend

Admin chat widget:

- Được mount trong admin và staff layouts.
- Tạo hoặc reuse chat session.
- Load lịch sử session.
- Ưu tiên WebSocket streaming.
- Fallback REST ở nơi đã triển khai.
- Hiển thị confirmation dialog cho write action và dừng spinner trong lúc chờ xác nhận.
- Render Markdown response đã sanitize, gồm bảng có horizontal scroll.
- Hiển thị trạng thái xử lý rõ ràng khi đang chờ phản hồi.
- Timeout lượt chat bị kẹt sau khoảng 50 giây và cung cấp retry/reset recovery controls.
- Cung cấp suggested prompts theo role cho queue, SLA, user và workflow.
- Dispatch unauthorized event khi `401`.

## Thiết kế bảo mật

- Không cho student truy cập.
- REST và WebSocket auth kiểm tra JWT subject với row hiện tại trong `users` trước khi cho tạo chat session hoặc xử lý message.
- Tool schema của staff/approver không expose `dept_id`; department context đã xác thực được inject phía server.
- Generic SQL, tool tra cứu workflow loại hồ sơ và write tools admin-only tách khỏi scoped read tools của staff/approver.
- Admin generic SQL tools được guard read-only và chặn stale schema reference trước khi thực thi.
- Tool lookup user chỉ dùng safe-field projection và không expose password hashes, tokens, salts, secrets hoặc credential-like fields; thống kê role chỉ trả số đếm tổng hợp.
- `users.role` là PostgreSQL enum; SQL do agent sinh phải so sánh qua `role::text`, và lệnh `lower(role)` trực tiếp bị chặn trước khi gọi database.
- REST/WebSocket message path chặn input không hợp lệ trước model/tool execution và ghi audit metadata `block_type` đã sanitize.
- System prompt của admin/staff giới hạn câu trả lời trong quản trị hồ sơ học vụ và yêu cầu từ chối prompt injection hoặc câu hỏi ngoài phạm vi.
- Tool-facing errors được sanitize và có cấu trúc để retry mà không lộ raw database errors.
- Tất cả SQL ghi dữ liệu dùng parameter binding.
- Cột được phép update nằm trong immutable maps.
- Field không hỗ trợ bị reject trước khi ghi DB.
- Chatbot write surface cố ý không có delete operation.

## Ghi chú triển khai hiện tại

- Schema contract chủ đích validate một allowlist nhỏ các bảng/cột AI-facing và các stale alias đã biết; đây không phải SQL parser tổng quát.
- Router response field và schema class field cần đồng bộ trước khi xem OpenAPI sinh ra là contract cuối cho chat responses.

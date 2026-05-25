# Tài liệu Student Agent

## Mục đích

Student agent là trợ lý AI giới hạn theo vai trò sinh viên. Agent giúp sinh viên hiểu loại hồ sơ, kiểm tra hồ sơ của chính mình, xem chi tiết hồ sơ, biết các bước workflow và bắt đầu form nộp hồ sơ khi phù hợp.

## Vị trí runtime

| Item | Giá trị |
|---|---|
| App | `apps/ai-worker` |
| Router prefix | `/api/v1/student-chat` |
| Router chính | `src/agents/student_agent/router.py` |
| Toolkit | `src/agents/student_agent/toolkit.py` |
| Read tools | `src/agents/student_agent/tools/read_tools.py` |
| Form tool | `src/agents/student_agent/tools/form_tools.py` |
| Frontend page | `/student/chatbot` |

## Phân quyền

- Chỉ user role `STUDENT` được dùng student chat API.
- WebSocket auth dùng message đầu tiên `{ "type": "auth", "token": "<jwt>" }`; JWT không được nhận qua query string URL.
- Session history scope theo owner.
- Read tool luôn filter document bằng `student_id = :user_id`.
- Toolkit không expose SQL database toolkit tổng quát cho LLM.

## API public

| Method | Path | Mô tả |
|---|---|---|
| `POST` | `/api/v1/student-chat/sessions` | Tạo session chat cho sinh viên. |
| `POST` | `/api/v1/student-chat/message` | Gửi message không streaming. |
| `GET` | `/api/v1/student-chat/sessions/{session_id}/history` | Lấy lịch sử session của owner. |
| `WS` | `/api/v1/student-chat/ws/{session_id}` | Chat streaming có hỗ trợ form action. |

## Luồng event WebSocket

1. Client mở `/api/v1/student-chat/ws/{session_id}`.
2. Client gửi auth message.
3. Server trả `auth_ok` khi token và role hợp lệ.
4. Client gửi chat message.
5. Server có thể gửi `progress` để hiển thị trạng thái đang tìm kiếm hoặc đang sinh câu trả lời.
6. Server chỉ stream token câu trả lời assistant/LLM qua message `stream`; chunk từ tool, human và system được lọc trước khi tới client.
7. Server gửi `done` khi trả lời xong.
8. Nếu agent cần form, server gửi `form_action` payload.
9. Frontend render dynamic form.
10. Client submit form qua backend document API.
11. Client gửi `form_result` để agent tiếp tục hội thoại.

## Luồng hoạt động Student agent (Mermaid)

```mermaid
flowchart TD
    A["Client mở WS /ws/{session_id}"] --> B["Gửi auth token"]
    B --> C{"JWT hợp lệ và role là STUDENT?"}
    C -- Không --> C1["Gửi lỗi và đóng 1008"]
    C -- Có --> D["auth_ok và xác nhận session thuộc owner"]

    D --> E["Client gửi message"]
    E --> F["Rate limit và input guardrail"]
    F -->|Chặn| F1["Trả lỗi guardrail"]
    F -->|Cho phép| G{"Khớp direct form request?"}

    G -- Có --> H["Tải form payload"]
    H --> I{"Payload action == show_form?"}
    I -- Không --> I1["Trả câu trả lời lỗi dự phòng"]
    I -- Có --> J["Lưu pending form trong Redis TTL=600"]
    J --> K["Gửi form_action(show_form)"]

    G -- Không --> G1{"Là yêu cầu danh sách hồ sơ độ tin cậy cao?"}
    G1 -- Có --> G2["Gọi trực tiếp get_my_documents"]
    G2 --> S
    G1 -- Không --> L["Khởi tạo agent và nạp history"]
    L --> M["Chạy agent stream"]
    M --> N{"Có interrupt request_document_submission?"}
    N -- Có --> O["Hydrate payload nếu cần"]
    O --> P{"Hydration thành công?"}
    P -- Không --> P1["Trả câu trả lời form unavailable"]
    P -- Có --> Q["Lưu pending form trong Redis TTL=600"]
    Q --> K

    N -- Không --> R["Chỉ stream token assistant"]
    R --> S["Output guardrail"]
    S --> T["Gửi done và persist turns"]

    K --> U["Client submit hoặc hủy form"]
    U --> V["Gửi form_result"]
    V --> W{"Có pending form trong Redis?"}
    W -- Không --> W1["Trả lỗi form expired"]
    W -- Có --> X{"Nếu success, document khớp owner/type/status?"}
    X -- Không --> X1["Trả lỗi xác minh"]
    X -- Có --> Y["Resume agent với approved hoặc rejected"]
    Y --> Z["Xóa pending form"]
```

## Tools

| Tool | Khả năng | Truy cập dữ liệu |
|---|---|---|
| `get_my_documents` | Liệt kê hồ sơ của sinh viên hiện tại theo status tùy chọn. | SQL tham số hoá, scope theo `student_id`. |
| `get_my_document_detail` | Lấy chi tiết một hồ sơ thuộc sở hữu sinh viên. | SQL tham số hoá theo `student_id` và document ID. |
| `get_document_types` | Liệt kê loại hồ sơ khả dụng. | Dữ liệu document type public/active. |
| `get_document_type_process` | Mô tả workflow của loại hồ sơ theo ID. | Workflow của document type + tra cứu department. |
| `get_document_type_process_by_name` | Tìm và mô tả workflow theo tên/query. | Lexical search đã giới hạn/sanitize terms. |
| `request_document_submission` | Kích hoạt hiển thị form cho loại hồ sơ. | Trả structured form action payload. |

## User journey điển hình

### Hỏi trạng thái

User: “Hồ sơ của em đang ở bước nào?”

1. Agent gọi `get_my_documents` hoặc `get_my_document_detail`.
2. Tool chỉ trả hồ sơ thuộc sinh viên đang đăng nhập.
3. Agent tóm tắt status, phòng/bước phụ trách và việc cần làm tiếp theo.

### Hỏi quy trình

User: “Quy trình xin giấy xác nhận sinh viên như thế nào?”

1. Agent gọi `get_document_type_process_by_name`.
2. Tool match loại hồ sơ và format các bước workflow.
3. Agent giải thích phòng ban, vai trò và SLA bằng tiếng Việt.

### Bắt đầu nộp hồ sơ

User: “Em muốn nộp đơn này.”

1. Agent nhận diện loại hồ sơ.
2. Agent gọi `request_document_submission`.
3. Router trả form action.
4. Frontend render form widget.
5. Sinh viên submit e-form qua backend document API.
6. Form result được gửi lại WebSocket để tiếp tục hội thoại.

## Memory và persistence

- Chat session lưu trong `chat_sessions`.
- Chat message lưu trong `chat_messages`.
- Agent checkpointer khởi tạo khi AI worker startup.
- Session ownership được kiểm tra trước khi đọc history hoặc ghi message.

## Guardrails

- Role enforcement chặn non-student.
- Row-level filter ngăn xem hồ sơ sinh viên khác.
- SQL hardcoded và parameterized.
- Module input guardrail nằm trong `guardrails/`, helper bảo mật nằm trong `security/`.
- WebSocket auth fail đóng kết nối với policy code `1008`.

## Hành vi frontend

Trang `/student/chatbot`:

- Yêu cầu access token và role student.
- Tạo session qua REST.
- Mở WebSocket để streaming.
- Append token assistant theo stream.
- Render dynamic form action nhúng.
- Có thể submit form result và resume conversation.
- Có retry/reconnect cho lỗi được hỗ trợ.

## Ghi chú triển khai hiện tại

- Router hiện trả các field như `answer`, `intent`, `requires_form`, `form_payload`; cần kiểm tra OpenAPI sinh ra vì schema class nên được đồng bộ với router behavior.
- Student agent chủ yếu đọc dữ liệu; việc nộp hồ sơ thật vẫn đi qua backend document API, không ghi trực tiếp bằng agent.

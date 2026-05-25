# Student Agent — Mô tả luồng hoạt động

## Tổng quan kiến trúc

```mermaid
graph TD
    Student["👤 Sinh viên"] -->|HTTP / WebSocket| Router["router.py\nFastAPI Router"]
    Router -->|invoke| Pipeline["_run_pipeline_call\n(Semaphore 10)"]
    Pipeline -->|build + run| AgentCore["agent.py\nbuild_agent / run_agent"]
    AgentCore -->|LangChain| LLM["Claude / LLM"]
    AgentCore -->|tools| Toolkit["toolkit.py\nbuild_toolkit"]
    Toolkit --> ReadTools["read_tools.py\nget_my_documents\nget_document_types\n..."]
    Toolkit --> FormTool["form_tools.py\nrequest_document_submission"]
    AgentCore -->|checkpoint| Memory["MemorySaver\nCheckpointer"]
    Router -->|dual-write| ConvMemory["conversation.py\nRedis + PostgreSQL"]
    Router -->|HITL state| Redis["Redis\nstudent_hitl:{user}:{session}"]
```

---

## 1. Luồng chat thông thường (không cần form)

```mermaid
sequenceDiagram
    participant S as Sinh viên
    participant R as Router
    participant RL as Rate Limiter (Redis)
    participant P as Pipeline
    participant A as Agent (LangChain)
    participant T as Tools (DB)
    participant M as Memory (Redis + PG)

    S->>R: POST /message {message, session_id}
    R->>RL: check rate limit (30 req/min)
    RL-->>R: allowed
    R->>R: verify session ownership (PostgreSQL)
    R->>P: _run_pipeline_call(message, user, session_id)
    Note over P: acquire semaphore (≤10 concurrent)<br/>timeout 12s
    P->>A: _invoke_agent → build_agent + run_agent
    A->>M: load_history (Redis → PG fallback)
    A->>A: ainvoke({messages})
    A->>T: tool call (get_my_documents / get_document_types ...)
    T-->>A: kết quả SQL (scoped by user_id)
    A-->>P: reply (str)
    P-->>R: {answer, requires_form=False}
    R->>M: _persist_turn (background task)
    R-->>S: StudentChatResponse {answer}
```

---

## 2. Luồng HITL — Sinh viên yêu cầu nộp đơn

### 2a. Phát hiện & hiển thị form

```mermaid
sequenceDiagram
    participant S as Sinh viên
    participant R as Router
    participant P as Pipeline
    participant A as Agent
    participant F as form_tools.py
    participant Redis as Redis (HITL store)

    S->>R: "Tôi muốn nộp đơn xin bảo lưu"
    R->>P: _run_pipeline_call
    P->>A: _invoke_agent

    alt Phát hiện trực tiếp qua regex
        A->>A: _is_direct_form_request → True
        A->>F: load_document_submission_payload(user_id, doc_type_id)
        F->>F: SELECT document_types WHERE id = :doc_type_id
        F-->>A: {action:"show_form", form_schema:{...}}
        A->>Redis: _store_pending_form (TTL 600s)
        A-->>R: {requires_form:True, form_payload}
    else Agent tự quyết định dùng tool
        A->>A: ainvoke → LLM chọn tool
        A->>F: request_document_submission(user_id, doc_type_id)
        Note over A: HumanInTheLoopMiddleware<br/>raises GraphInterrupt
        A-->>R: GraphInterrupt với form payload
        R->>R: _extract_form_payload + _hydrate_form_payload
        R->>Redis: _store_pending_form (TTL 600s)
        R-->>S: {requires_form:True, form_payload}
    end

    R-->>S: form_payload {doc_type_id, form_schema, ...}
```

### 2b. Sinh viên submit form → Agent resume

```mermaid
sequenceDiagram
    participant S as Sinh viên
    participant FE as Frontend
    participant BE as Backend API
    participant R as Router (WS)
    participant Redis as Redis
    participant A as Agent

    S->>FE: Điền form và submit
    FE->>BE: POST /api/v1/documents (HTTP API thông thường)
    BE-->>FE: document_id (đã tạo)
    FE->>R: WS send {type:"form_result", success:true, document_id}
    R->>Redis: _get_pending_form → lấy payload đang chờ
    R->>A: _run_resume_pipeline_call(session_id, user, approved=True)
    A->>A: resume_agent → Command(resume=[HumanMessage("Sinh viên đã nộp form thành công")])
    A-->>R: reply (xác nhận)
    R->>R: _clear_pending_form (Redis)
    R-->>S: stream reply + {type:"done"}

    alt Sinh viên hủy form
        FE->>R: WS send {type:"form_result", success:false}
        R->>A: resume_agent(approved=False)
        A-->>R: "Đã hủy thao tác nộp đơn theo yêu cầu của bạn."
        R-->>S: stream reply + {type:"done"}
    end
```

---

## 3. Quyết định gợi ý form khiếu nại điểm (agent-level)

```mermaid
flowchart TD
    MSG["Tin nhắn sinh viên"] --> ROUTER["Router chuyển vào run_agent"]
    ROUTER --> AGENT{"Agent hiểu ý định"}
    AGENT -- "Hỏi quy định/quy trình/thời hạn/lệ phí" --> INFO["Trả lời thông tin, không mở form"]
    AGENT -- "Mô tả vấn đề sai điểm/phúc khảo" --> SUGGEST["Gợi ý loại đơn phù hợp\n+ hỏi có muốn điền không"]
    AGENT -- "Xác nhận rõ muốn điền/nộp đơn" --> TOOL["request_document_submission"]
    TOOL --> HITL["Router trả form_action/show_form"]
```

---

## 4. Guardrails — Kiểm tra đầu vào

```mermaid
flowchart LR
    INPUT["Tin nhắn\nsinh viên"] --> JB["detect_jailbreak\n(regex)"]
    JB -- Phát hiện --> BLOCK1["❌ Từ chối:\n'Tôi không thể thực\nhiện yêu cầu này'"]
    JB -- Qua --> PII["detect_pii\n(CMND, SĐT, email)"]
    PII -- Phát hiện --> BLOCK2["❌ Từ chối:\n'Không gửi TTCN qua chat'"]
    PII -- Qua --> OT["detect_off_topic\n(on/off topic hints)"]
    OT -- Lạc đề --> BLOCK3["❌ Từ chối:\n'Chỉ hỗ trợ câu hỏi về đơn từ'"]
    OT -- Qua --> NEMO{NeMo\nloaded?}
    NEMO -- Không --> PASS["✅ Cho qua"]
    NEMO -- Có --> NEMO_CHECK["NeMo generate_async\nsemantic check"]
    NEMO_CHECK -- Từ chối --> BLOCK4["❌ NeMo block"]
    NEMO_CHECK -- OK --> PASS
```

---

## 5. Memory — Lưu trữ hội thoại

```mermaid
flowchart TD
    TURN["Kết thúc lượt chat\n(answer ≠ None)"] --> RW["_persist_turn\n(background task)"]
    RW --> REDIS_W["Redis RPUSH\nstudent_chat:history:{session_id}\nTTL: 2h"]
    RW --> PG_W["PostgreSQL INSERT\nchat_messages\n(retry ≤5, jitter backoff)"]

    READ["_invoke_agent\ncần lịch sử"] --> REDIS_R["Redis LRANGE\n(last 20 msgs)"]
    REDIS_R -- Cache hit --> USE["Dùng trực tiếp"]
    REDIS_R -- Cache miss --> PG_R["PostgreSQL SELECT\nchat_messages ORDER BY seq_num"]
    PG_R --> USE
```

---

## 6. Cơ chế phân quyền & bảo mật

| Lớp | Cơ chế |
|-----|--------|
| **Auth** | JWT HS256 — `verify_jwt_token` → `require_student` (403 nếu role ≠ student) |
| **Rate limit** | Token bucket Redis Lua — 30 req/min/user; fails open khi Redis lỗi |
| **Session ownership** | `_ensure_owned_session` — kiểm tra `user_id` trên `chat_sessions` |
| **SQL injection** | Không dùng `SQLDatabaseToolkit`; mọi query là parameterized SQL cố định |
| **Row-level security** | Mọi query scoped `WHERE student_id = :user_id` |
| **HITL state** | Redis key `student_hitl:{user_id}:{session_id}` TTL 600s |
| **Concurrency** | Semaphore asyncio — tối đa 10 pipeline đồng thời; timeout 12s/45s |

---

## 7. Tools của Student Agent

| Tool | Mô tả | Ghi DB? |
|------|-------|---------|
| `get_my_documents` | Danh sách hồ sơ của sinh viên (filter by status) | Không |
| `get_my_document_detail` | Chi tiết một hồ sơ (scoped by user_id) | Không |
| `get_document_types` | Danh sách loại hồ sơ active | Không |
| `get_document_type_process` | Quy trình xử lý theo doc_type_id | Không |
| `get_document_type_process_by_name` | Quy trình xử lý theo tên | Không |
| `request_document_submission` | **HITL trigger** — lấy form schema, raise GraphInterrupt | Không |

> Tool `request_document_submission` bị intercept bởi `HumanInTheLoopMiddleware` trước khi thực thi, khiến graph tạm dừng và trả form schema về frontend.

---

## 8. WebSocket protocol

```
Client                          Server
  |                               |
  |-- {type:"auth", token:"..."}->|  (first message)
  |<---- {type:"auth_ok"} --------|
  |                               |
  |-- {type:"message", message}-->|
  |<-- {type:"stream", tokens}---|  (word-batched, 35ms interval)
  |<-- {type:"done", intent} ----|
  |                               |
  |-- {type:"message", ...} ----->|  (khi agent yêu cầu form)
  |<-- {type:"form_action",       |
  |     action:"show_form",       |
  |     doc_type_id,              |
  |     form_schema} -------------|
  |                               |
  |  [Sinh viên điền & submit]    |
  |-- {type:"form_result",        |
  |    success:true/false} ------>|
  |<-- {type:"stream", tokens} --|
  |<-- {type:"done"} ------------|
```

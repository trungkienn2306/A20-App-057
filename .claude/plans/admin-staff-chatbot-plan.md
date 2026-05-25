# Implementation Plan: Admin/Staff/Approver Chatbot (SQL Agent)

## Tóm tắt yêu cầu

Xây dựng chatbot mới cho **Admin**, **Staff**, **Approver** dựa trên LangChain SQL Agent pattern:
- **Admin**: tạo phòng ban, loại đơn, cấu hình quy trình xử lý, quản lý user, và các use case quản trị khác thông qua ngôn ngữ tự nhiên
- **Staff/Approver**: hỏi đáp thông tin hệ thống — đơn cần xử lý, thống kê, xem đơn nào cần xem trước, trạng thái workflow
- **Không dùng cho Student** — Student đã có chatbot riêng tại `apps/ai-worker/src/agents/chatbot/`

## Phân tích hệ thống hiện tại

### Student Chatbot (đã có)
- LangGraph pipeline: `context_enrichment → intent_router → schema_linker → sql_generator → security_validator → syntax_checker → query_executor → answer_synthesizer`
- State machine: `ChatState` TypedDict
- Router: FastAPI WebSocket + REST tại `/api/v1/chat/`
- Security: rate limiter, input guardrails, SQL validator, role-based filtering
- Memory: Redis + PostgreSQL dual-write conversation history

### Database Schema (từ backend models)
- `users` (id, email, role, dept_id, status)
- `departments` (id, name, type: OFFICE/FACULTY)
- `document_types` (id, name, workflow_steps, form_schema, sla_hours, is_active)
- `documents` (id, title, status, doc_type_id, submitter_id, dept_id, submission_type, file_url, form_data, extracted_data)
- `approvals` (id, document_id, actor_id, action, step_index, dept_id, comment, previous_status, new_status)
- `notifications` (id, user_id, ...)

---

## Kiến trúc tổng quan

```
apps/ai-worker/src/agents/
├── chatbot/          ← Student chatbot (KHÔNG SỬA)
└── admin_agent/      ← MỚI: Admin/Staff/Approver SQL Agent
    ├── __init__.py
    ├── router.py              # FastAPI endpoints (WS + REST)
    ├── schemas.py             # Pydantic request/response
    ├── agent.py               # LangChain SQL Agent orchestrator
    ├── tools/
    │   ├── __init__.py
    │   ├── read_tools.py      # SELECT-only tools (Staff/Approver)
    │   ├── write_tools.py     # INSERT/UPDATE tools (Admin only)
    │   └── toolkit.py         # Role-based toolkit factory
    ├── prompts/
    │   ├── __init__.py
    │   ├── system.py          # System prompts per role
    │   └── examples.py        # Few-shot examples
    ├── security/
    │   ├── __init__.py
    │   ├── sql_guard.py       # DML prevention for non-admin
    │   └── row_filter.py      # Row-level security (dept scoping)
    ├── memory/
    │   ├── __init__.py
    │   └── conversation.py    # Reuse pattern từ student chatbot
    └── guardrails/
        ├── __init__.py
        └── input_rail.py      # Input validation
```

### Khác biệt so với Student Chatbot

| Aspect | Student Chatbot | Admin/Staff Agent |
|--------|----------------|-------------------|
| Architecture | LangGraph pipeline tự build | LangChain SQL Agent (ReAct) |
| SQL generation | Custom nodes (schema_linker → sql_generator) | LangChain SQLDatabaseToolkit |
| Write ops | Không | Admin: có (controlled) |
| Scope | Thông tin đơn của student | Toàn bộ hệ thống |
| Security | Row filter by user_id | Row filter by role + dept_id |

---

## Các Phase triển khai

### Phase 1: Core Agent Setup
**Files**: `agent.py`, `tools/toolkit.py`, `prompts/system.py`

1. Tạo `SQLDatabase` connection từ `DATABASE_URL` (read-only connection cho staff/approver)
2. Wrap `SQLDatabaseToolkit` với role-based filtering:
   - **Staff/Approver**: chỉ cung cấp `sql_db_list_tables`, `sql_db_schema`, `sql_db_query` (SELECT only), `sql_db_query_checker`
   - **Admin**: thêm `write_tools` cho INSERT/UPDATE operations
3. System prompt per role:
   - **Staff**: "Bạn là trợ lý cho nhân viên xử lý đơn. Bạn chỉ có thể đọc dữ liệu. Luôn filter theo dept_id={dept_id}."
   - **Approver**: "Bạn là trợ lý cho người duyệt đơn. Bạn chỉ có thể đọc dữ liệu."
   - **Admin**: "Bạn là trợ lý quản trị. Bạn có thể đọc và tạo/cập nhật dữ liệu. KHÔNG ĐƯỢC DELETE."
4. Few-shot examples cho các câu hỏi thường gặp

### Phase 2: Security Layer
**Files**: `security/sql_guard.py`, `security/row_filter.py`

1. **SQL Guard**: middleware kiểm tra SQL trước khi execute
   - Staff/Approver: BLOCK tất cả DML (INSERT/UPDATE/DELETE/DROP/ALTER/TRUNCATE)
   - Admin: ALLOW INSERT/UPDATE, BLOCK DELETE/DROP/ALTER/TRUNCATE
   - Whitelist tables cho admin write: `departments`, `document_types`, `users`
2. **Row Filter**: tự động inject WHERE clause
   - Staff: filter `documents` by `dept_id = {user.dept_id}` và `status IN (assigned statuses)`
   - Approver: filter by `dept_id` và `step` matching role
   - Admin: không filter (full access)
3. **Human-in-the-loop**: cho Admin write operations, confirm trước khi execute

### Phase 3: Read Tools (Staff/Approver)
**Files**: `tools/read_tools.py`

Custom tools beyond SQLDatabaseToolkit:
1. `get_pending_documents` — đơn cần xử lý, sorted by SLA urgency
2. `get_document_detail` — chi tiết 1 đơn cụ thể
3. `get_workload_stats` — thống kê số đơn theo trạng thái
4. `get_sla_alerts` — đơn sắp/đã quá SLA
5. `search_documents` — tìm đơn theo keyword/filters

### Phase 4: Write Tools (Admin Only)
**Files**: `tools/write_tools.py`

1. `create_department` — tạo phòng ban mới
2. `update_department` — cập nhật thông tin phòng ban
3. `create_document_type` — tạo loại đơn mới với workflow_steps
4. `update_document_type` — cập nhật loại đơn, form_schema
5. `configure_workflow` — cấu hình quy trình xử lý (workflow_steps JSON)
6. `manage_user_role` — gán/thay đổi role, dept cho user

Mỗi write tool:
- Validate input trước khi execute
- Call backend service layer thay vì raw SQL (reuse existing services)
- Log audit trail
- Require confirmation step

### Phase 5: Router & API Endpoints
**Files**: `router.py`, `schemas.py`

1. Mount tại `/api/v1/admin-chat/` (tách biệt student chatbot)
2. Endpoints:
   - `POST /sessions` — tạo session (chỉ ADMIN/STAFF/APPROVER)
   - `WebSocket /ws/{session_id}` — streaming chat
   - `GET /sessions/{session_id}/history` — lịch sử chat
   - `POST /message` — REST fallback
3. Auth: reuse JWT verify, thêm guard `require_non_student`
4. Rate limiting: reuse existing `RateLimiter`

### Phase 6: Memory & Conversation
**Files**: `memory/conversation.py`

1. Reuse pattern từ student chatbot (`append_turn`, `load_history`, `maybe_compress`)
2. Dùng chung tables `chat_sessions`, `chat_messages` với thêm column hoặc tag phân biệt agent_type
3. Redis cache cho conversation context

### Phase 7: Frontend Integration
**Files**: `apps/frontend/src/components/admin-chat/`, `apps/frontend/src/services/adminChat.ts`

1. Chat widget component cho admin/staff dashboard
2. WebSocket client connect tới `/api/v1/admin-chat/ws/`
3. Hiển thị confirmation dialog khi Admin thực hiện write operations
4. Badge hiển thị số đơn cần xử lý (quick stat)

### Phase 8: Testing
**Files**: `tests/`

1. Unit tests cho security layer (sql_guard, row_filter)
2. Unit tests cho tools (read_tools, write_tools)
3. Integration tests cho agent pipeline
4. E2E tests cho WebSocket streaming
5. Security tests: verify Staff cannot write, Admin cannot DELETE

---

## Dependencies

```
Phase 1 (Core Agent) → Phase 2 (Security) → Phase 3 (Read Tools)
                                            → Phase 4 (Write Tools)
Phase 1 + 2 → Phase 5 (Router)
Phase 5 → Phase 6 (Memory)
Phase 5 → Phase 7 (Frontend)
Phase 1-6 → Phase 8 (Testing)
```

Phases 3, 4 có thể chạy song song sau Phase 2.

---

## Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| SQL injection qua LLM-generated queries | CRITICAL | SQL Guard + parameterized queries + SQLDatabaseToolkit built-in checker |
| Admin vô tình xóa data qua chatbot | HIGH | Block DELETE, require confirmation, audit log |
| Staff xem data ngoài phòng ban | HIGH | Row-level filter by dept_id, enforced at tool level |
| LLM hallucinate schema/table names | MEDIUM | SQLDatabaseToolkit auto-discovers schema |
| Performance — complex queries on large tables | MEDIUM | Query timeout + LIMIT enforcement |
| Prompt injection từ user input | MEDIUM | Input guardrails + system prompt hardening |

---

## Tech Stack bổ sung

```
langchain-community    # SQLDatabaseToolkit, SQLDatabase  
langchain-anthropic    # ChatAnthropic (đã có)
langgraph             # Agent orchestration (đã có)
```

---

## Estimated Effort

| Phase | Complexity | Effort |
|-------|-----------|--------|
| Phase 1: Core Agent | MEDIUM | 2h |
| Phase 2: Security | HIGH | 2h |
| Phase 3: Read Tools | MEDIUM | 1.5h |
| Phase 4: Write Tools | HIGH | 2h |
| Phase 5: Router | LOW | 1h |
| Phase 6: Memory | LOW | 1h |
| Phase 7: Frontend | MEDIUM | 2h |
| Phase 8: Testing | HIGH | 3h |
| **Total** | | **~14.5h** |

# Agentic Chatbot: Hỏi Đáp Quy Trình Đơn Từ cho Sinh Viên

**Mục tiêu:** Sinh viên hỏi bằng ngôn ngữ tự nhiên (tiếng Việt) về trạng thái đơn, quy trình xử lý, ai đang giữ đơn, SLA... → Agent tự động truy vấn DB và trả lời chính xác.

**Deploy target:** `apps/ai-worker/` — service riêng (port 8001), tách biệt khỏi backend CRUD (port 8000).

**Tham khảo kiến trúc:**
- [ActiveWizards — Text-to-SQL Agent](https://activewizards.com/blog/the-text-to-sql-agent-perfected-a-robust-architecture)
- [AWS — Robust Text-to-SQL with Self-Correction](https://aws.amazon.com/blogs/machine-learning/build-a-robust-text-to-sql-solution-generating-complex-queries-self-correcting-and-querying-diverse-data-sources/)

---

## 1. Kiến trúc Tổng Quan (High-Level Architecture)

```mermaid
flowchart TB
    subgraph USER["Sinh viên"]
        Q["Câu hỏi tiếng Việt"]
    end

    subgraph AGENT["Agentic Chatbot Pipeline (ai-worker:8001)"]
        direction TB

        A[/"① Intent Router"/]
        B[/"② Context Enrichment<br/>(User Context + Conversation Memory)"/]
        C[/"③ Schema Linker<br/>(YAML Keyword Matching)"/]
        D[/"④ SQL Generator<br/>(LLM + Prompt Template)"/]
        E{{"⑤ Security Validator<br/>READ-ONLY? Authorized tables?"}}
        F{{"⑥ Syntax & Cost Checker<br/>EXPLAIN dry-run"}}
        G[/"⑦ Query Executor<br/>(AsyncPG read-only)"/]
        H[/"⑧ Answer Synthesizer<br/>(LLM tổng hợp tiếng Việt)"/]
        ERR[/"⑨ Self-Correction Loop<br/>(Error → Re-prompt → Retry)"/]
    end

    subgraph INFRA["Infrastructure"]
        DB[(PostgreSQL<br/>Read-Only)]
        YAML[(schema_metadata.yaml)]
        MEM[(Redis<br/>Conversation Memory)]
    end

    Q --> A
    A -->|"data_query"| B
    A -->|"greeting"| H
    B --> C
    C --> YAML
    C --> D
    D --> E
    E -->|"✅ PASS"| F
    E -->|"❌ BLOCK"| H
    F -->|"✅ PASS"| G
    F -->|"❌ FAIL"| ERR
    ERR -->|"retry ≤ 3"| D
    ERR -->|"max retries"| H
    G --> H
    G --> DB
    B --> MEM
    H --> Q

    style A fill:#4A90D9,color:#fff
    style E fill:#E74C3C,color:#fff
    style F fill:#E67E22,color:#fff
    style ERR fill:#9B59B6,color:#fff
    style H fill:#27AE60,color:#fff
```

---

## 2. Luồng Xử Lý Chi Tiết (Detailed Flow)

```mermaid
sequenceDiagram
    participant SV as Sinh viên
    participant IR as ① Intent Router
    participant CE as ② Context Enrichment
    participant SL as ③ Schema Linker (YAML)
    participant SG as ④ SQL Generator
    participant SV2 as ⑤ Security Validator
    participant SC as ⑥ Syntax Checker
    participant QE as ⑦ Query Executor
    participant AS as ⑧ Answer Synthesizer
    participant DB as PostgreSQL

    SV->>IR: "Đơn xin nghỉ thi của em đang ở bước nào?"
    
    IR->>IR: Phân loại intent
    alt greeting
        IR->>AS: Trả lời trực tiếp (không cần DB)
        AS->>SV: "Chào bạn, mình có thể giúp gì?"
    else data_query / process_query
        IR->>CE: intent=data_query hoặc process_query
    end

    CE->>CE: Inject user_id từ JWT<br/>Load conversation history
    CE->>SL: enriched_context

    SL->>SL: Keyword match câu hỏi → top-k tables<br/>Match: documents, document_types,<br/>approvals, departments
    SL->>SG: relevant_schema_context (DDL từ YAML)

    SG->>SG: LLM generate SQL<br/>(SELECT only, WHERE student_id=:user_id)
    SG->>SV2: generated_sql

    SV2->>SV2: Check: no DROP/DELETE/UPDATE<br/>Check: only authorized tables<br/>Check: WHERE student_id=:user_id present
    alt ❌ Blocked
        SV2->>AS: "Query không an toàn"
        AS->>SV: "Xin lỗi, mình không thể thực hiện yêu cầu này."
    else ✅ Pass
        SV2->>SC: validated_sql
    end

    SC->>DB: EXPLAIN (dry-run)
    alt ❌ Syntax Error
        SC->>SG: error_message + retry
        Note over SG,SC: Self-Correction Loop (max 3)
    else ✅ Pass
        SC->>QE: approved_sql
    end

    QE->>DB: Execute SELECT
    DB->>QE: result_rows
    QE->>AS: query_results + original_question

    AS->>AS: LLM tổng hợp câu trả lời<br/>tiếng Việt, thân thiện
    AS->>SV: "Đơn xin nghỉ thi của bạn hiện đang<br/>ở Bước 1 - Khoa CNTT phê duyệt.<br/>Phòng ban đang xem xét.<br/>Hạn SLA: còn 12 tiếng."
```

---

## 3. Chi Tiết Từng Layer

### ① Intent Router

| Intent | Mô tả | Action |
|--------|--------|--------|
| `greeting` | Chào hỏi, xã giao | → Answer Synthesizer (template) |
| `data_query` | Hỏi dữ liệu cụ thể (trạng thái đơn, ai duyệt, SLA...) | → Full SQL pipeline |
| `process_query` | Hỏi quy trình xử lý loại đơn nào đó | → SQL pipeline (query `document_types.workflow_steps` JSONB) |
| `out_of_scope` | Không liên quan hệ thống | → Từ chối lịch sự |

> **Lưu ý:** Không có docs/FAQ riêng. Mọi thông tin quy trình đều nằm trong `document_types.workflow_steps` JSONB → cả `data_query` và `process_query` đều đi qua SQL pipeline.

### ② Context Enrichment

```python
# Pre-fetch danh sách loại đơn active (cache 5 phút)
doc_types = await db.execute(
    "SELECT id, name, description, sla_hours FROM document_types WHERE is_active = true"
)
# Ví dụ kết quả:
# [
#   {"id": "uuid-1", "name": "Đơn xin nghỉ vắng thi", "sla_hours": 48},
#   {"id": "uuid-2", "name": "Đơn xin bảo lưu", "sla_hours": 72},
#   {"id": "uuid-3", "name": "Đơn xin chuyển ngành", "sla_hours": 120},
# ]

enriched = {
    "user_id": jwt_claims["sub"],         # UUID sinh viên
    "user_role": "STUDENT",               # Chỉ SV mới dùng chatbot
    "conversation_history": last_5_turns,  # Giải quyết coreference
    "original_question": raw_input,
    "available_doc_types": doc_types,      # ← Danh sách loại đơn active
}
```

**Quan trọng:**
- `user_id` LUÔN inject từ server (JWT), KHÔNG BAO GIỜ từ câu hỏi của SV → chống IDOR.
- `available_doc_types` được **pre-fetch và cache** (TTL 5 phút), inject vào prompt để LLM biết hệ thống đang có loại đơn nào → sinh SQL `WHERE doc_type_id = :id` chính xác thay vì đoán tên bằng `ILIKE`.

### ③ Schema Linker (YAML Keyword Matching)

**Cách tiếp cận:** Với 6 bảng hiện tại, dùng **YAML file + keyword matching** thay vì vector embedding. Đơn giản, không cần pgvector, không cần embedding API, dễ cập nhật.

**Schema metadata file (`schema_metadata.yaml`):**

```yaml
tables:
  documents:
    description_vi: >
      Hồ sơ/đơn từ của sinh viên. Chứa trạng thái (status),
      bước hiện tại (current_step_index), phòng ban đang xử lý
      (current_dept_id), hạn SLA (sla_deadline), loại nộp (submission_type).
    keywords:
      - đơn
      - hồ sơ
      - trạng thái
      - status
      - nộp
      - bước
      - SLA
      - hạn
    ddl: |
      documents(id UUID PK, student_id UUID FK→users,
        doc_type_id UUID FK→document_types,
        submission_type VARCHAR, current_step_index INT,
        current_dept_id UUID FK→departments,
        status VARCHAR, locked_by_id UUID,
        sla_deadline TIMESTAMP,
        created_at TIMESTAMP, updated_at TIMESTAMP)

  document_types:
    description_vi: >
      Loại đơn: tên, SLA, luồng workflow N bước
      (workflow_steps JSONB), form schema.
    keywords:
      - loại đơn
      - quy trình
      - workflow
      - bước
      - SLA
      - nghỉ thi
      - bảo lưu
      - chuyển ngành
    ddl: |
      document_types(id UUID PK, name VARCHAR, description TEXT,
        sla_hours INT, is_active BOOL, allow_scan BOOL,
        allow_eform BOOL, workflow_steps JSONB, form_schema JSONB)

  approvals:
    description_vi: >
      Lịch sử duyệt đơn: ai duyệt (actor_id),
      hành động gì (action), ở bước nào (step_index), ghi chú (comment).
    keywords:
      - duyệt
      - từ chối
      - phê duyệt
      - lịch sử
      - reject
      - approve
      - ghi chú
      - comment
    ddl: |
      approvals(id UUID PK, document_id UUID FK→documents,
        actor_id UUID FK→users, action VARCHAR,
        step_index INT, dept_id UUID FK→departments,
        previous_status VARCHAR, new_status VARCHAR,
        comment TEXT, created_at TIMESTAMP)

  departments:
    description_vi: "Phòng ban: tên, mã, loại (OFFICE/FACULTY)."
    keywords:
      - phòng
      - khoa
      - phòng ban
      - department
    ddl: |
      departments(id UUID PK, name VARCHAR, code VARCHAR, type VARCHAR)

  users:
    description_vi: "Thông tin người dùng: tên, email, vai trò, phòng ban."
    keywords:
      - người dùng
      - sinh viên
      - nhân viên
      - staff
      - tên
    ddl: |
      users(id UUID PK, full_name VARCHAR, email VARCHAR,
        role VARCHAR, department_id UUID FK→departments)

  notifications:
    description_vi: "Thông báo: tiêu đề, nội dung, trạng thái đã đọc."
    keywords:
      - thông báo
      - notification
      - đọc
      - chưa đọc
    ddl: |
      notifications(id UUID PK, user_id UUID FK→users,
        title VARCHAR, body TEXT, is_read BOOL, created_at TIMESTAMP)
```

**Keyword matching flow:**
1. Tokenize câu hỏi SV (lowercase, remove diacritics optional)
2. Đếm keyword matches cho mỗi table
3. Chọn top-k tables có score > 0
4. Nối DDL + description_vi vào prompt cho SQL Generator

**Khi nào cập nhật:** Thêm/sửa bảng trong DB → sửa file YAML → deploy lại ai-worker.

> **Nâng cấp trong tương lai:** Khi số lượng bảng tăng lên đáng kể (>20 bảng), keyword matching sẽ không đủ chính xác. Lúc đó nên chuyển sang **pgvector + embedding**:
> 1. Thêm extension `CREATE EXTENSION vector` vào PostgreSQL
> 2. Tạo bảng `schema_embeddings(table_name, column_name, description_vi, embedding vector(1536))`
> 3. Embed mô tả bảng/cột bằng embedding model (ví dụ `text-embedding-3-small`)
> 4. Schema Linker chuyển từ keyword match → `ORDER BY embedding <=> :question_vec LIMIT 5`
> 5. Thêm Alembic post-migration hook để tự re-embed khi schema thay đổi
>
> Ngưỡng chuyển đổi đề xuất: **>20 bảng** hoặc khi keyword matching cho kết quả sai >10% trên Langfuse dashboard.

### ④ SQL Generator — Prompt Template

```
Bạn là SQL assistant cho hệ thống quản lý đơn từ đại học.
Database: PostgreSQL 15.

CONTEXT (schema liên quan):
{schema_context}

CÁC LOẠI ĐƠN HIỆN CÓ TRONG HỆ THỐNG:
{available_doc_types}
(Dùng doc_type_id UUID để filter, KHÔNG dùng ILIKE trên tên.)

RÀNG BUỘC BẮT BUỘC:
- CHỈ sinh ra SELECT. KHÔNG BAO GIỜ INSERT/UPDATE/DELETE/DROP.
- MỌI query trên bảng documents PHẢI có WHERE student_id = :user_id
- Khi SV hỏi về loại đơn cụ thể → match tên với available_doc_types → dùng WHERE doc_type_id = '<uuid>'
- Dùng parameter binding (:user_id), không string concat.
- JOIN document_types để lấy tên loại đơn, workflow_steps.
- JOIN departments để lấy tên phòng ban thay vì UUID.
- Dùng workflow_steps JSONB: workflow_steps->step_index để lấy action_label.
- Format timestamp thành 'DD/MM/YYYY HH24:MI'.

USER CONTEXT:
- user_id: {user_id}
- Câu hỏi: {question}
- Lịch sử hội thoại: {conversation_history}

Sinh ra đúng 1 câu SQL và không gì khác.
```

### ⑤ Security Validator

```python
BLOCKED_KEYWORDS = {"DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE", "GRANT"}
ALLOWED_TABLES = {"documents", "document_types", "approvals", "departments", "users", "notifications"}

def validate(sql: str, user_id: str) -> bool:
    # 1. Keyword blocklist
    if any(kw in sql.upper() for kw in BLOCKED_KEYWORDS):
        return False
    # 2. Table allowlist
    if not all(t in ALLOWED_TABLES for t in extract_tables(sql)):
        return False
    # 3. Mandatory student_id filter (chống IDOR)
    if "documents" in sql and f":user_id" not in sql:
        return False
    return True
```

### ⑥ Syntax & Cost Checker

```python
async def check_syntax(sql: str) -> tuple[bool, str]:
    try:
        await db.execute(f"EXPLAIN {sql}", {"user_id": user_id})
        return True, ""
    except Exception as e:
        return False, str(e)
```

### ⑦ Query Executor

- Chạy trên **read-only connection** (DB user `chatbot_reader`, chỉ có quyền SELECT)
- Timeout: 5 giây
- Row limit: 50 rows max
- Connection pool riêng cho chatbot (ai-worker process)

### ⑧ Answer Synthesizer

```
Bạn là trợ lý sinh viên thân thiện. Trả lời bằng tiếng Việt.

Dữ liệu từ DB:
{query_results}

Câu hỏi gốc: {original_question}

Quy tắc:
- Trả lời ngắn gọn, rõ ràng, thân thiện.
- Dùng tên phòng ban (không UUID).
- Hiển thị trạng thái bằng emoji (✅ ⏳ ❌).
- Nếu đơn quá hạn SLA, cảnh báo nhẹ nhàng.
- KHÔNG tiết lộ tên nhân viên cụ thể (chỉ nói "phòng ban X").
- Nếu không có dữ liệu, nói "Bạn chưa có đơn nào" thay vì nói lỗi kỹ thuật.
```

### ⑨ Self-Correction Loop

```mermaid
flowchart LR
    A[SQL Error] --> B[Extract error message]
    B --> C[Append error to prompt:<br/>"SQL trước bị lỗi: {error}.<br/>Hãy sửa lại."]
    C --> D[Re-generate SQL]
    D --> E{Retry count}
    E -->|"< 3"| F[Validate lại]
    E -->|"≥ 3"| G[Fallback: xin lỗi SV]
```

---

## 4. Mapping Câu Hỏi SV → SQL Pattern

| Câu hỏi mẫu | SQL Pattern |
|---|---|
| "Đơn của em đang ở đâu?" | `SELECT d.status, dept.name, dt.name FROM documents d JOIN departments dept ON d.current_dept_id=dept.id JOIN document_types dt ON d.doc_type_id=dt.id WHERE d.student_id=:user_id ORDER BY d.created_at DESC` |
| "Ai đang xử lý đơn?" | `SELECT dept.name, d.status FROM documents d JOIN departments dept ON d.current_dept_id=dept.id WHERE d.student_id=:user_id AND d.status NOT IN ('APPROVED_FINAL','REJECTED')` |
| "Đơn còn bao lâu hết hạn?" | `SELECT dt.name, d.sla_deadline, d.sla_deadline - NOW() AS remaining FROM documents d JOIN document_types dt ON d.doc_type_id=dt.id WHERE d.student_id=:user_id AND d.status NOT IN ('APPROVED_FINAL','REJECTED')` |
| "Đơn em bị từ chối vì sao?" | `SELECT a.comment, a.created_at, dept.name FROM approvals a JOIN departments dept ON a.dept_id=dept.id WHERE a.document_id IN (SELECT id FROM documents WHERE student_id=:user_id) AND a.action='REJECTED' ORDER BY a.created_at DESC` |
| "Em nộp đơn nghỉ thi quy trình thế nào?" | LLM match "nghỉ thi" → `uuid-1` từ `available_doc_types` → `SELECT dt.name, dt.workflow_steps, dt.sla_hours, dt.allow_scan, dt.allow_eform FROM document_types dt WHERE dt.id = 'uuid-1'` → Answer Synthesizer parse workflow_steps JSONB thành danh sách bước |
| "Đơn em đã qua những bước nào?" | `SELECT a.action, a.step_index, dept.name, a.created_at FROM approvals a JOIN departments dept ON a.dept_id=dept.id WHERE a.document_id=:doc_id ORDER BY a.step_index` |

---

## 5. Bảo Mật & Ràng Buộc

| # | Ràng buộc | Cách enforce |
|---|-----------|-------------|
| 1 | SV chỉ xem đơn của mình | `WHERE student_id = :user_id` (inject server-side) |
| 2 | Chỉ SELECT, không mutation | Keyword blocklist + read-only DB user (`chatbot_reader`) |
| 3 | Không lộ tên nhân viên xử lý | Answer Synthesizer filter |
| 4 | Không lộ đơn SV khác | Security Validator check |
| 5 | Rate limit | 10 queries/phút/SV (Redis sliding window) |
| 6 | Query timeout | 5 giây max |
| 7 | Row limit | 50 rows max |
| 8 | DB user read-only | `chatbot_reader` chỉ có GRANT SELECT |

---

## 6. Tech Stack

Dùng OpenAI-compatible API để dễ dàng swap provider (OpenAI, Gemini, local LLM...).

| Component | Technology |
|-----------|-----------|
| LLM | gpt-4o-mini (qua OpenAI API) |
| Schema Linker | YAML keyword matching (không cần embedding) |
| Query Executor | AsyncPG read-only pool |
| Conversation Memory | Redis (TTL 30 phút) |
| Framework | LangGraph, LangChain |
| API | FastAPI WebSocket + REST (ai-worker:8001) |
| Observability | Langfuse (v3.169.0) |
| Service | `apps/ai-worker/` — FastAPI app riêng, tách biệt backend |

> **Lộ trình nâng cấp LLM:** gpt-4o-mini hiện tại đủ cho text-to-SQL đơn giản (6 bảng, query patterns lặp lại). Nếu cần accuracy cao hơn cho query phức tạp, có thể swap sang gpt-4o hoặc claude-sonnet mà không cần sửa code (chỉ đổi config `llm_model`).

---

## 7. Lộ Trình Nâng Cấp (Future Upgrades)

| Trigger | Nâng cấp | Effort | Status |
|---------|----------|--------|--------|
| >20 bảng trong DB | Schema Linker → pgvector embedding | 2 ngày | 🔮 Future |
| Cần hỗ trợ staff/admin | Role-based intent routing + SQL constraints | 2 ngày | ✅ **Phase 7 — trong plan** |
| Query patterns phức tạp | Swap gpt-4o-mini → gpt-4o | Config only | 🔮 Future |
| Cần FAQs ngoài DB | Thêm RAG document store (Markdown/PDF) | 3 ngày | 🔮 Future |
| Multi-language (EN/VI) | Language detection + bilingual prompts + UI toggle | 1 ngày | ✅ **Phase 7 — trong plan** |
| Cần audit trail đầy đủ | `chat_audit_logs` table + async logger + admin dashboard | 1 ngày | ✅ **Phase 7 — trong plan** |

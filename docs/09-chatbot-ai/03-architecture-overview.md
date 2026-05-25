# Chatbot Architecture Overview

> Tài liệu ngắn gọn về kiến trúc, flow và sequence diagram của agentic chatbot.

---

## 1. System Architecture

```mermaid
graph TB
    subgraph Client["Browser (Next.js)"]
        UI[Chat UI<br/>ChatButton / ChatWindow]
        WS_HOOK[useChatWebSocket]
    end

    subgraph AIWorker["ai-worker :8001 (Python / FastAPI)"]
        ROUTER[WebSocket Router<br/>first-message auth]
        PIPELINE[LangGraph Pipeline]
        GUARD[Guardrails<br/>NeMo + Guardrails AI]
        MEM[Memory Layer<br/>Redis + PostgreSQL]
        AUDIT[Audit Logger]
    end

    subgraph Backend["backend :8000 (FastAPI CRUD)"]
        API[REST API]
    end

    subgraph Infra["Infrastructure (Docker)"]
        PG[(PostgreSQL 15<br/>shared DB)]
        REDIS[(Redis 7<br/>conversation cache)]
        MINIO[(MinIO<br/>file storage)]
        LANGFUSE[Langfuse :3001<br/>observability]
    end

    UI <-->|WebSocket tokens stream| WS_HOOK
    WS_HOOK <-->|ws://localhost:8001/api/v1/chat/ws| ROUTER
    UI <-->|REST| API

    ROUTER --> GUARD
    GUARD --> PIPELINE
    PIPELINE --> MEM
    PIPELINE -->|traces| LANGFUSE
    PIPELINE -->|read-only| PG
    MEM --> REDIS
    MEM -->|dual-write| PG
    AUDIT -->|INSERT| PG
    API --> PG
    API --> REDIS
    API --> MINIO
```

---

## 2. LangGraph Pipeline

```mermaid
graph LR
    START([START]) --> PAR

    subgraph PAR["asyncio.gather()  ←  parallel"]
        IR[intent_router<br/>LLM classify]
        CE[context_enrichment<br/>load history + doc_types]
    end

    PAR --> INTENT{intent?}

    INTENT -->|greeting / out_of_scope| AS
    INTENT -->|data_query / process_query| SL

    SL[schema_linker<br/>keyword → DDL] --> SG
    SG[sql_generator<br/>LLM → SQL] --> SEC

    SEC[security_validator<br/>whitelist + IDOR] -->|BLOCKED| AS
    SEC -->|PASS| SYN

    SYN[syntax_checker<br/>sqlparse] -->|FAIL| SC
    SC[self_correction<br/>retry ≤ 3] -->|retry| SG
    SC -->|max retries| AS

    SYN -->|PASS| QE
    QE[query_executor<br/>AsyncPG, timeout 5s] --> AS

    AS[answer_synthesizer<br/>LLM stream 35ms batch] --> OG
    OG[output_guardrail<br/>PII redact + toxicity] --> END_NODE([END])
```

---

## 3. Request / Response Sequence

```mermaid
sequenceDiagram
    participant Browser
    participant AIWorker as ai-worker (WS)
    participant Redis
    participant LLM as LLM API
    participant PG as PostgreSQL

    Browser->>AIWorker: WebSocket connect
    Browser->>AIWorker: {"type":"auth","token":"<jwt>"}
    AIWorker-->>Browser: {"type":"auth_ok","user_id":"..."}

    Browser->>AIWorker: {"message":"Đơn em đang ở đâu?","session_id":null}

    Note over AIWorker: Rate limit check (Redis token bucket)
    Note over AIWorker: NeMo input rail (topic / jailbreak / PII)

    par asyncio.gather
        AIWorker->>LLM: intent classification
        AIWorker->>Redis: load conversation history
    end

    LLM-->>AIWorker: {"intent":"data_query"}
    Redis-->>AIWorker: [turn_0, turn_1, ...]

    AIWorker->>LLM: generate SQL
    LLM-->>AIWorker: SELECT ... WHERE student_id = :user_id

    Note over AIWorker: SQL validator (whitelist + IDOR check)
    Note over AIWorker: Syntax checker (sqlparse)

    AIWorker->>PG: execute query (read-only, timeout 5s)
    PG-->>AIWorker: [{...rows...}]

    AIWorker->>LLM: synthesize answer (stream)
    loop every ~35ms
        LLM-->>AIWorker: token batch
        AIWorker-->>Browser: {"type":"stream","tokens":"Đơn của bạn..."}
    end

    AIWorker-->>Browser: {"type":"stream_end","intent":"data_query"}
    AIWorker-->>Browser: {"type":"done","session_id":"uuid","timestamp":"..."}

    Note over AIWorker: fire-and-forget (background)
    AIWorker->>Redis: append_turn (sync)
    AIWorker->>PG: dual-write chat_messages (async task)
    AIWorker->>PG: insert audit_log (async task)
```

---

## 4. Memory & Persistence

```mermaid
graph TD
    AT[append_turn] -->|sync| RL[Redis List<br/>chat:history:uid:sid<br/>TTL 2h]
    AT -->|fire-and-forget| DW[_bounded_db_write]
    DW --> CM[(chat_messages<br/>append-only)]

    SJ[sync_job — every 5min] -->|delta reconcile| CM
    SJ -->|scan keys TTL < 15min| RL

    LH[load_history] -->|hit| RL
    LH -->|miss → warm cache| CM
    LH --> CH[conversation_history<br/>injected into prompt]

    MC[maybe_compress<br/>after-response] -->|> 10 exchanges| LLM_C[LLM summarize]
    LLM_C -->|cache| RS[Redis String<br/>chat:summary:uid:sid]
    MC -->|LTRIM| RL
```

---

## 5. Defense-in-Depth

```mermaid
graph TD
    INPUT[User message] --> RL[Rate Limiter<br/>10 req/min · Redis token bucket]
    RL -->|429| ERR[Error response]
    RL -->|OK| NI[NeMo Input Rails<br/>topic · jailbreak · PII]
    NI -->|blocked| ERR
    NI -->|pass| PIPE[Core Pipeline<br/>intent → schema → SQL gen]
    PIPE --> SV[SQL Validator<br/>whitelist + IDOR per role]
    SV -->|blocked| ERR
    SV -->|pass| SC2[Syntax Checker + Self-Correction]
    SC2 --> QE2[Query Executor<br/>read-only · 5s timeout]
    QE2 --> AS2[Answer Synthesizer]
    AS2 --> OG2[Output Rail<br/>PII redact · toxicity · relevancy]
    OG2 -->|fail| FB[Fallback response]
    OG2 -->|pass| RESP[Streaming response to user]
```

---

## 6. Role-Based Access

| Role | documents filter | Allowed intents |
|------|-----------------|-----------------|
| `STUDENT` | `WHERE student_id = :user_id` | data_query, process_query |
| `STAFF` | `WHERE current_dept_id = :user_dept_id` | + stats_query, workload_query |
| `APPROVER` | `WHERE current_dept_id = :user_dept_id` | + stats_query, workload_query |
| `ADMIN` | không bắt buộc | tất cả intents |

---

## 7. Key Config

| Setting | Default | Ghi chú |
|---------|---------|---------|
| Port ai-worker | `8001` | Tách biệt khỏi backend `:8000` |
| Port Langfuse | `3001` | Self-hosted Docker |
| Token batch window | `35ms` | Giảm WebSocket frames ~20x |
| Query timeout | `5s` | AsyncPG execute |
| Max rows | `50` | LIMIT tự động |
| Rate limit | `10 req/min` | Per user, Redis token bucket |
| Conversation TTL | `2h` | Redis key TTL |
| Sync interval | `5min` | Redis → PostgreSQL reconcile |
| Compress threshold | `10 exchanges` | Trigger LLM summary |
| Max retries | `3` | Self-correction loop |
| Concurrent pipelines | `20` | asyncio.Semaphore |
| WS per user | `1` | Redis set guard |

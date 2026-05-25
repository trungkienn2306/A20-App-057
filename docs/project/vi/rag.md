# Tài liệu RAG

## Mục đích

RAG service trả lời câu hỏi tiếng Việt bằng tài liệu nội bộ đã index vào Neo4j. Pipeline kết hợp text retrieval, graph evidence tùy chọn, reranking, context packing và LLM answer generation.

## Vị trí runtime

| Item | Giá trị |
|---|---|
| App | `apps/ai-worker` |
| API prefix | `/api/v1/rag` |
| Query route | `POST /api/v1/rag/query` |
| Router | `src/rag/retrieval/router.py` |
| Service | `src/rag/retrieval/service.py` |
| Store | `src/rag/retrieval/neo4j_store.py` |
| Context packer | `src/rag/retrieval/context.py` |
| Answer generator | `src/rag/retrieval/answer_generator.py` |

## Pipeline tổng quan

```mermaid
flowchart LR
    Q[User query] --> E[Embed query]
    E --> H[Hybrid text retrieval]
    E --> G[Optional graph retrieval]
    H --> R[Jina rerank]
    R --> C[Context packing]
    G --> C
    C --> A[LLM answer generation]
    A --> OUT[Answer + text citations + metadata]
```

## Query API

### Request

```json
{
  "query": "Quy trình xin giấy xác nhận sinh viên như thế nào?",
  "session_id": "optional-session-id",
  "top_k": 8
}
```

### Response

```json
{
  "answer": "...",
  "citations": [
    {
      "chunk_id": "uet-policy-001#chunk-3",
      "document_name": "Student Handbook",
      "legal_path": "Quy chế > Điều 3",
      "page_start": 2,
      "page_end": 2
    }
  ],
  "metadata": {
    "candidate_count": 8,
    "text_candidate_count": 8,
    "reranked_count": 8,
    "context_chunk_count": 8,
    "graph_evidence_count": 2,
    "graph_status": "success",
    "graph_error_type": null,
    "rerank_status": "success",
    "rerank_error_type": null
  }
}
```

Public citations hiện chỉ expose text chunks. Graph evidence được dùng trong prompt context nhưng chưa trả thành danh sách citation riêng.

## Text retrieval lane

`HybridSearcher.search()` chạy hai chiến lược retrieval song song:

| Chiến lược | Neo4j access | Mục đích |
|---|---|---|
| Vector search | `chunk_embedding` vector index | Semantic similarity trên embedding của chunk. |
| Full-text search | `chunk_fulltext` full-text index | Lexical matching trên content, legal path và keywords. |

Hành vi merge hiện tại:

1. Vector và full-text search chạy bằng `asyncio.gather`.
2. Kết quả dedupe theo `chunk_id`.
3. Nếu trùng chunk, giữ score cao nhất.
4. Source labels được nối lại.
5. Sort giảm dần theo score.

Ghi chú: dual-lane plan có nhắc RRF fusion, nhưng code hiện tại merge/dedupe theo best score, chưa phải reciprocal-rank fusion rõ ràng.

## Graph retrieval lane

Graph retrieval bật bằng `rag_graph_retrieval_enabled`.

Các bước:

1. Trim query.
2. Tái sử dụng query embedding từ text retrieval để semantic match `Entity.embedding` qua `entity_embedding` vector index.
3. Đồng thời match entity theo `Entity.name`, `Entity.normalized_name`, `Entity.aliases`.
4. Dedupe entity IDs với semantic matches được ưu tiên trước.
5. Lấy relation một hop mà một endpoint nằm trong entity đã match.
6. Chuyển relation rows thành `GraphEvidence`.
7. Tính score bằng `confidence * weight`.
8. Dedupe theo `(subject, predicate, object, source_chunk_ids)`.
9. Sort theo score và giới hạn `top_k`.

Metadata runtime báo lane này bằng `graph_status = "skipped"`, `"success"` hoặc `"degraded"` tương ứng với trường hợp graph retrieval bị tắt, chạy thành công, hoặc lỗi nhưng text lane vẫn tiếp tục.

`GraphPathEvidence` đã có trong model cho hướng path retrieval tương lai, nhưng runtime hiện dùng one-hop `GraphEvidence`.

## Reranking

Jina reranker nhận:

- query
- candidate chunk documents
- model name
- top-N cap

Hành vi:

- Thiếu API key thì bỏ qua rerank và giữ thứ tự gốc.
- Jina lỗi hoặc timeout thì degrade về top chunks ban đầu.
- Rerank thành công sẽ rebuild score từ Jina relevance score và đánh dấu source là `rerank`.

## Context packing

`build_context()` hỗ trợ hai mode.

### Text-only context

```text
[1] Document: Student Handbook
Path: Academic Procedures > Confirmation Letter
Content: ...
```

### Text + graph context

```text
TEXT EVIDENCE:
[T1] Document: Student Handbook
Path: Academic Procedures > Confirmation Letter
Content: ...

GRAPH EVIDENCE:
[G1] Student confirmation request --REQUIRES--> Valid student status
Source chunks: uet-policy-001#chunk-3
Score: 0.88
```

Prompt answer yêu cầu LLM chỉ dùng evidence được cung cấp, xem context là untrusted, trả lời tiếng Việt, cite text evidence bằng `[1]`/`[T1]`, và cite graph relations bằng `[G1]` khi giải thích quan hệ.

## Schema index Neo4j

| Element | Mô tả |
|---|---|
| `Document` / `SourceDocument` | Metadata tài liệu nguồn. |
| `Chunk` | Text chunks với content, legal path, keywords, embedding. |
| `Entity` | Entity chuẩn hóa với name, normalized name, aliases, description. |
| `MENTIONS` | Quan hệ chunk-to-entity. |
| Semantic relations | Graph facts entity-to-entity như `REQUIRES`, `APPLIES_TO`, `PART_OF`, `PROHIBITS`, `DEFINED_BY`, `HAS_THRESHOLD`, `RESPONSIBLE_FOR`, `AMENDS`, `RELATES_TO`. |

Indexes/constraints:

- Unique document ID.
- Unique chunk ID.
- Unique entity ID.
- Full-text index cho chunks.
- Full-text index cho entities.
- Vector index `chunk_embedding` dùng cosine similarity.

## Ingestion pipeline

CLI ingestion đọc markdown nội bộ và xây corpus RAG:

1. Load markdown.
2. Normalize/parse hierarchy và tables.
3. Build canonical KG documents và chunks.
4. Tùy chọn enrich metadata.
5. Tùy chọn extract knowledge graph entities/relations.
6. Embed chunks.
7. Build ingest report.
8. Validate hoặc write constraints/data vào Neo4j.

Embeddings dùng API tương thích OpenAI với model, base URL, dimensions và batch size cấu hình.

## Cấu hình

Các setting chính:

| Setting | Mục đích |
|---|---|
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Kết nối Neo4j. |
| `ANSWER_BASE_URL`, `ANSWER_API_KEY`, `ANSWER_MODEL` | LLM sinh câu trả lời. |
| `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION` | Embedding model. |
| `RAG_RETRIEVAL_VECTOR_TOP_K` | Số candidate vector lane. |
| `RAG_RETRIEVAL_FULLTEXT_TOP_K` | Số candidate full-text lane. |
| `RAG_GRAPH_RETRIEVAL_ENABLED` | Bật graph retrieval lane riêng. |
| `RAG_GRAPH_TOP_K` | Giới hạn graph evidence. |
| `RAG_GRAPH_ENTITY_TOP_K` | Giới hạn entity match. |
| `RAG_CONTEXT_MAX_CHUNKS` | Số text chunk tối đa đưa vào context. |
| `JINA_RERANK_API_KEY`, `JINA_RERANK_MODEL`, `JINA_RERANK_BASE_URL`, `JINA_RERANK_TOP_N` | Cấu hình Jina reranker. |

Ghi chú triển khai: nên kiểm tra `.env.example` vì có thể lệch tên setting graph; code hỗ trợ `rag_graph_retrieval_enabled` và `rag_graph_top_k`.

## Observability

Trace steps:

- `rag.embed_query`
- `rag.hybrid_search`
- `rag.graph_retrieve`
- `rag.jina_rerank`
- `rag.context_pack`
- `rag.answer_generate`

Metadata response runtime ghi candidate counts, reranked counts, context chunk counts, graph evidence counts, rerank status và graph status/error fields. Trace spans còn ghi thêm embedding model cùng pricing/cost details khi có cấu hình.

## Failure modes

| Failure | Hành vi |
|---|---|
| Query rỗng | Request validation / bad request. |
| Không có context | Fallback tiếng Việt cố định: không tìm thấy bằng chứng đủ chắc chắn. |
| Jina unavailable | Trả top chunks ban đầu, không rerank. |
| Graph unavailable | Tiếp tục text lane và đánh dấu graph degraded trong metadata. |
| LLM unavailable | API route trả service error. |
| Neo4j unavailable | Retrieval fail và route trả unavailable/error status. |

## Vùng test coverage

Unit tests cover:

- End-to-end service flow.
- Graph lane success và degraded behavior.
- Context formatting với text và graph evidence.
- Graph retriever row mapping, scoring, dedupe, top-k cap.
- Jina reranker ordering và fallback.
- Router status mapping và top-k validation.
- Config defaults và pricing fallback.

## Cải tiến đề xuất tiếp theo

1. Triển khai RRF rõ ràng hoặc document lý do chọn best-score merge.
2. Trả graph evidence thành structured public citations khi hữu ích.
3. Thêm unit test trực tiếp cho hybrid search merge behavior.
4. Đồng bộ `.env.example` với graph retrieval settings.
5. Thêm bộ evaluation cho faithfulness và citation coverage của RAG.

# RAG Documentation

## Purpose

The RAG service answers Vietnamese questions using institutional source documents indexed into Neo4j. It combines text retrieval, optional graph evidence, reranking, context packing, and LLM answer generation.

## Runtime location

| Item | Value |
|---|---|
| App | `apps/ai-worker` |
| API prefix | `/api/v1/rag` |
| Query route | `POST /api/v1/rag/query` |
| Router | `src/rag/retrieval/router.py` |
| Service | `src/rag/retrieval/service.py` |
| Store | `src/rag/retrieval/neo4j_store.py` |
| Context packer | `src/rag/retrieval/context.py` |
| Answer generator | `src/rag/retrieval/answer_generator.py` |

## High-level pipeline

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

Public citations currently expose text chunks only. Graph evidence is used inside the prompt context but is not returned as a separate public citation list.

## Text retrieval lane

`HybridSearcher.search()` runs two retrieval strategies concurrently:

| Strategy | Neo4j access | Purpose |
|---|---|---|
| Vector search | `chunk_embedding` vector index | Semantic similarity over chunk embeddings. |
| Full-text search | `chunk_fulltext` full-text index | Lexical matching over content, legal path, and keywords. |

Current merge behavior:

1. Vector and full-text searches run with `asyncio.gather`.
2. Results are deduplicated by `chunk_id`.
3. If duplicate chunks appear, the highest score is kept.
4. Source labels are concatenated.
5. Results are sorted by descending score.

Note: the dual-lane plan mentions RRF fusion, but current code implements best-score merge/dedupe rather than explicit reciprocal-rank fusion.

## Graph retrieval lane

Graph retrieval is enabled by `rag_graph_retrieval_enabled`.

Steps:

1. Trim query.
2. Reuse the query embedding from text retrieval to semantically match `Entity.embedding` through the `entity_embedding` vector index.
3. Also match entities lexically by `Entity.name`, `Entity.normalized_name`, and `Entity.aliases`.
4. Deduplicate entity IDs with semantic matches first.
5. Fetch one-hop relations where either endpoint is a matched entity.
6. Convert relation rows into `GraphEvidence`.
7. Score evidence as `confidence * weight`.
8. Deduplicate by `(subject, predicate, object, source_chunk_ids)`.
9. Sort by score and cap to `top_k`.

Runtime metadata reports this lane as `graph_status = "skipped"`, `"success"`, or `"degraded"` depending on whether graph retrieval is disabled, succeeds, or fails open while the text lane continues.

`GraphPathEvidence` exists in models for future path-based retrieval, but runtime graph retrieval currently uses one-hop `GraphEvidence`.

## Reranking

The Jina reranker receives:

- query
- candidate chunk documents
- model name
- top-N cap

Behavior:

- If API key is missing, rerank is skipped and original ordering is preserved.
- If Jina errors or times out, the system degrades to original top chunks.
- Successful rerank rebuilds chunk scores from Jina relevance scores and marks source as `rerank`.

## Context packing

`build_context()` supports two modes.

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

The answer prompt tells the LLM to use only provided evidence, treat context as untrusted, answer in Vietnamese, cite text evidence with `[1]`/`[T1]`, and cite graph relations with `[G1]` only when explaining relationships.

## Neo4j index schema

| Element | Description |
|---|---|
| `Document` / `SourceDocument` | Source document metadata. |
| `Chunk` | Text chunks with content, legal path, keywords, and embedding. |
| `Entity` | Canonical entities with name, normalized name, aliases, description, embedding text, and semantic embedding. |
| `MENTIONS` | Chunk-to-entity relation. |
| Semantic relations | Entity-to-entity graph facts such as `REQUIRES`, `APPLIES_TO`, `PART_OF`, `PROHIBITS`, `DEFINED_BY`, `HAS_THRESHOLD`, `RESPONSIBLE_FOR`, `AMENDS`, `RELATES_TO`. |

Indexes/constraints:

- Unique document ID.
- Unique chunk ID.
- Unique entity ID.
- Full-text index for chunks.
- Full-text index for entities.
- Vector index `chunk_embedding` with cosine similarity.
- Vector index `entity_embedding` with cosine similarity.

## Ingestion pipeline

The ingestion CLI reads institutional markdown and builds the RAG corpus:

1. Load markdown.
2. Normalize/parse hierarchy and tables.
3. Build canonical KG documents and chunks.
4. Optionally enrich metadata.
5. Optionally extract knowledge graph entities/relations.
6. Embed chunks.
7. Build ingest report.
8. Validate or write Neo4j constraints/data.

Embeddings use OpenAI-compatible embedding APIs with configurable model, base URL, dimensions, and batch size. Existing Neo4j entities can be backfilled with semantic embeddings by running `apps/ai-worker/scripts/backfill_entity_embeddings.py`; the script builds entity embedding text from entity fields plus adjacent relation context and writes `Entity.embedding` without re-ingesting source documents.

## Configuration

Key settings include:

| Setting | Purpose |
|---|---|
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Neo4j connection. |
| `ANSWER_BASE_URL`, `ANSWER_API_KEY`, `ANSWER_MODEL` | Answer-generation LLM. |
| `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION` | Embedding model. |
| `RAG_RETRIEVAL_VECTOR_TOP_K` | Vector lane candidate count. |
| `RAG_RETRIEVAL_FULLTEXT_TOP_K` | Full-text lane candidate count. |
| `RAG_GRAPH_RETRIEVAL_ENABLED` | Enable separate graph retrieval lane. |
| `RAG_GRAPH_TOP_K` | Graph evidence cap. |
| `RAG_GRAPH_ENTITY_TOP_K` | Entity match cap. |
| `RAG_CONTEXT_MAX_CHUNKS` | Maximum text chunks packed into context. |
| `JINA_RERANK_API_KEY`, `JINA_RERANK_MODEL`, `JINA_RERANK_BASE_URL`, `JINA_RERANK_TOP_N` | Jina reranker configuration. |

Implementation note: `.env.example` should be checked for naming drift around graph settings, because code supports `rag_graph_retrieval_enabled` and `rag_graph_top_k`.

## Observability

Trace steps:

- `rag.embed_query`
- `rag.hybrid_search`
- `rag.graph_retrieve`
- `rag.jina_rerank`
- `rag.context_pack`
- `rag.answer_generate`

Runtime response metadata records candidate counts, reranked counts, context chunk counts, graph evidence counts, rerank status, and graph status/error fields. Trace spans additionally capture embedding model plus pricing/cost details when configured.

## Failure modes

| Failure | Behavior |
|---|---|
| Empty query | Request validation / bad request. |
| No context | Fixed Vietnamese fallback: no solid evidence found. |
| Jina unavailable | Return original top chunks without reranking. |
| Graph unavailable | Continue with text lane and mark graph degraded in metadata. |
| LLM unavailable | Return service error through API route. |
| Neo4j unavailable | Retrieval fails and route returns unavailable/error status. |

## Test coverage areas

Unit tests cover:

- Service end-to-end flow.
- Graph lane success and degraded behavior.
- Context formatting with text and graph evidence.
- Graph retriever row mapping, scoring, dedupe, and top-k cap.
- Jina reranker ordering and fallback.
- Router status mapping and top-k validation.
- Config defaults and pricing fallback.

## Recommended next improvements

1. Implement explicit RRF or document why best-score merge is preferred.
2. Return graph evidence as structured public citations when useful.
3. Add direct unit tests for hybrid search merge behavior.
4. Align `.env.example` with graph retrieval settings.
5. Add evaluation datasets for RAG answer faithfulness and citation coverage.

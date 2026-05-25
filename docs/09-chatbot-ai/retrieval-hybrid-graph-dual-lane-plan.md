# Dual-Lane Hybrid Text + Graph Retrieval

## Current Implementation Summary

RAG retrieval now runs text retrieval and graph retrieval as two separate evidence lanes, then combines their outputs into one context for the answer LLM.

The implemented architecture:

```text
User query
   |
   +--> Hybrid text retrieval lane
   |       vector search
   |       fulltext search
   |       RRF fusion
   |       Jina rerank
   |       -> text evidence chunks
   |
   +--> Graph retrieval lane
           entity matching
           semantic relationship/path search
           graph fact ranking
           -> graph evidence facts/paths
   |
   +--> Combined context builder
           TEXT EVIDENCE
           GRAPH EVIDENCE
   |
   +--> LLM answer generation
```

## Current State

| Area | Current implementation |
|---|---|
| Text retrieval | `HybridSearcher.search()` runs vector search and fulltext search in parallel, then merges/dedupes candidates by `chunk_id`. |
| Text rerank | `JinaReranker` reranks text candidates only. Missing API key skips rerank; runtime errors degrade to candidate order. |
| Graph lane | `GraphRetriever.retrieve()` separately matches entities and retrieves one-hop semantic relations as `GraphEvidence`. |
| Graph expansion | `Neo4jRetrievalStore.graph_expand()` still exists, but `build_rag_answer_service()` passes `graph_top_k=0`, so it is not part of the default runtime path. |
| KG schema | `Entity` has `entity_id`, `name`, `normalized_name`, `entity_type`, aliases, confidence, and `source_chunk_ids`. |
| Relation schema | Semantic relations store relation type, description, source chunk IDs, keywords, weight, evidence text, and confidence. |
| Supported relation types | `PART_OF`, `APPLIES_TO`, `REQUIRES`, `PROHIBITS`, `VIOLATION_LEADS_TO`, `DEFINED_BY`, `HAS_THRESHOLD`, `RESPONSIBLE_FOR`, `AMENDS`, `RELATES_TO`. |
| Context packing | `build_context()` emits text-only numbered chunks when graph is empty, or separated `TEXT EVIDENCE` / `GRAPH EVIDENCE` sections when graph evidence exists. |
| Metadata | Result metadata includes text candidate counts, rerank status, context chunk count, graph evidence count, graph status, and graph error type. |

## Problem Solved

The previous graph step only found more text chunks through entity overlap. The current dual-lane path exposes structured graph knowledge to the LLM as first-class evidence.

Relationships such as these can now be represented directly:

```text
Hồ sơ xác nhận sinh viên --REQUIRES--> Minh chứng hợp lệ
Quy định học vụ --APPLIES_TO--> Sinh viên chính quy
Cán bộ phòng đào tạo --RESPONSIBLE_FOR--> Duyệt hồ sơ
Vi phạm thời hạn --VIOLATION_LEADS_TO--> Hồ sơ không được xử lý
```

The graph lane returns these relationships as graph facts, while the hybrid lane continues to return source text chunks for citation-worthy evidence.

## Target Design

### Lane 1: Hybrid Text Retrieval

Purpose: retrieve source text chunks that can be cited directly.

```text
query + embedding
-> vector search
-> fulltext search
-> RRF fusion
-> Jina rerank
-> top text chunks
```

Output type: `RetrievedChunk`.

Responsibilities:

- retrieve citation-worthy text
- preserve existing answer quality
- provide direct evidence for final claims
- remain functional even if graph lane fails

### Lane 2: Graph Entity/Relationship Retrieval

Purpose: retrieve structured facts and paths from the KG.

```text
query
-> match candidate entities
-> retrieve semantic relationships
-> retrieve short paths if useful
-> rank/dedupe graph facts
-> top graph evidence
```

Implemented output types:

- `GraphEvidence`: one relationship/fact
- `GraphPathEvidence`: DTO exists for future short multi-hop paths, but the current retriever uses one-hop `GraphEvidence` only

Responsibilities:

- expose semantic relationships to the LLM
- help answer dependency, eligibility, responsibility, threshold, and consequence questions
- provide source chunk IDs for auditability
- degrade cleanly when no graph evidence is found

## Implemented Data Models

Located in `apps/ai-worker/src/rag/retrieval/models.py`.

```python
@dataclass(frozen=True, slots=True)
class GraphEvidence:
    evidence_id: str
    subject: str
    predicate: str
    object: str
    score: float
    relation_type: str
    description: str = ""
    evidence_text: str = ""
    source_entity_ids: tuple[str, ...] = ()
    source_chunk_ids: tuple[str, ...] = ()
    confidence: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)
```

```python
@dataclass(frozen=True, slots=True)
class GraphPathEvidence:
    path_id: str
    nodes: tuple[str, ...]
    relationships: tuple[str, ...]
    score: float
    source_chunk_ids: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)
```

Extend `PackedContext`:

```python
@dataclass(frozen=True, slots=True)
class PackedContext:
    text: str
    citations: list[Citation]
    graph_evidence: list[GraphEvidence] = field(default_factory=list)
```

`PackedContext.text` remains the final formatted prompt context, and graph evidence is also retained on `PackedContext.graph_evidence` for metadata and tracing.

## Graph Retrieval Strategy

### Step 1: Entity matching

Use query terms against:

- `Entity.name`
- `Entity.normalized_name`
- `Entity.aliases`
- optionally entity descriptions and keywords through related relations

Initial matching can be lexical/fulltext-style before adding embeddings for entities.

### Step 2: Relationship retrieval

From matched entities, retrieve outgoing and incoming semantic relations:

```cypher
MATCH (source:Entity)-[r]->(target:Entity)
WHERE source.entity_id IN $entity_ids OR target.entity_id IN $entity_ids
  AND type(r) IN $semantic_relation_types
RETURN source, r, target
ORDER BY r.confidence DESC, r.weight DESC
LIMIT $top_k
```

### Step 3: Short path retrieval

Short path retrieval is not enabled in the current runtime. If multi-hop questions become important, add bounded paths with a small `max_depth`, likely `2`, to avoid noisy graph walks.

### Step 4: Ranking

Rank graph facts using a simple weighted score first:

```text
graph_score = relation.confidence * relation.weight * query_match_boost * source_overlap_boost
```

Possible boosts:

- subject/object name appears in query
- relation type matches intent words, e.g. `cần`, `yêu cầu` -> `REQUIRES`
- relation source chunks overlap with top text chunks
- relation has non-empty `evidence_text`

## Combined Context Format

Change `build_context()` so the LLM sees separated evidence sections.

Example:

```text
TEXT EVIDENCE:
[T1] Quy trình xử lý hồ sơ sinh viên — Tiếp nhận hồ sơ (trang 4)
Khi hồ sơ bị trả lại, sinh viên cần kiểm tra lý do, bổ sung thông tin hoặc minh chứng và gửi lại hồ sơ.

[T2] Hướng dẫn sử dụng cổng sinh viên — Theo dõi kết quả xử lý (trang 9)
Sinh viên có thể xem lý do hồ sơ bị trả lại trong mục chi tiết hồ sơ. Sau khi chỉnh sửa, chọn "Gửi lại".

GRAPH EVIDENCE:
[G1] Hồ sơ sinh viên --REQUIRES--> Minh chứng hợp lệ
Evidence: Hồ sơ cần minh chứng hợp lệ để được xử lý.
Source chunks: chunk-12, chunk-13

[G2] Hồ sơ bị trả lại --VIOLATION_LEADS_TO--> Yêu cầu bổ sung hoặc chỉnh sửa
Evidence: Hồ sơ thiếu thông tin sẽ chuyển sang trạng thái yêu cầu bổ sung.
Source chunks: chunk-18

[G3] Cán bộ phòng đào tạo --RESPONSIBLE_FOR--> Duyệt hồ sơ sinh viên
Source chunks: chunk-21
```

Prompt instruction update in `answer_generator.py`:

```text
Chỉ sử dụng TEXT EVIDENCE và GRAPH EVIDENCE để trả lời.
Ưu tiên TEXT EVIDENCE khi cần trích dẫn quy định hoặc câu chữ cụ thể.
Dùng GRAPH EVIDENCE để hiểu quan hệ giữa thủ tục, điều kiện, vai trò, trạng thái và hậu quả.
Nếu TEXT EVIDENCE và GRAPH EVIDENCE mâu thuẫn, nói rõ chưa đủ căn cứ và ưu tiên TEXT EVIDENCE.
Trích nguồn văn bản bằng [T1], [T2]. Chỉ nhắc graph evidence như [G1] khi cần giải thích quan hệ.
```

## Runtime Files

| File | Current responsibility |
|---|---|
| `apps/ai-worker/src/rag/retrieval/models.py` | Defines retrieval DTOs, including `GraphEvidence`, `GraphPathEvidence`, and `PackedContext.graph_evidence`. |
| `apps/ai-worker/src/rag/retrieval/graph_retriever.py` | Matches entities, retrieves relations, maps rows to `GraphEvidence`, dedupes, sorts, and caps top-k. |
| `apps/ai-worker/src/rag/retrieval/neo4j_store.py` | Provides vector search, fulltext search, entity matching, relation search, and legacy graph expansion methods. |
| `apps/ai-worker/src/rag/retrieval/hybrid_search.py` | Text retrieval lane for vector + fulltext candidates; default service disables its legacy graph expansion. |
| `apps/ai-worker/src/rag/retrieval/service.py` | Orchestrates embedding, hybrid search, graph retrieval, Jina rerank, context packing, answer generation, tracing, and metadata. |
| `apps/ai-worker/src/rag/retrieval/context.py` | Packs text and graph evidence into separated context sections. |
| `apps/ai-worker/src/rag/retrieval/answer_generator.py` | Generates Vietnamese answers from packed evidence and requests `[Tn]` / `[Gn]` citations. |
| `apps/ai-worker/src/rag/retrieval/tracing.py` | Emits RAG trace steps and safe metrics, including graph status/counts. |
| `apps/ai-worker/src/rag/config.py` | Contains feature flag and limits for retrieval, graph evidence, context chunks, answer model, and rerank. |
| `apps/ai-worker/tests/unit/rag/retrieval/test_graph_retriever.py` | Covers graph row mapping, dedupe, ranking, and top-k cap. |
| `apps/ai-worker/tests/unit/rag/retrieval/test_context.py` | Covers text-only and text+graph context formatting. |
| `apps/ai-worker/tests/unit/rag/retrieval/test_service.py` | Covers dual-lane orchestration, graph degraded behavior, metadata, tracing, and metrics. |

## Configuration

Current settings in `RagSettings`:

```python
rag_retrieval_vector_top_k: int = Field(default=20, gt=0)
rag_retrieval_fulltext_top_k: int = Field(default=20, gt=0)
rag_graph_retrieval_enabled: bool = True
rag_graph_top_k: int = Field(default=8, ge=0)
rag_graph_entity_top_k: int = Field(default=8, ge=0)
rag_context_max_chunks: int = Field(default=8, gt=0)
jina_rerank_top_n: int = Field(default=8, gt=0)
```

The current rollout uses one-hop relations only. Path-depth and graph-timeout settings are not part of the runtime config yet.

## Implementation Phases and Status

### Phase 1: Preserve and Stabilize Text Lane

1. Implement or confirm RRF-based hybrid retrieval.
2. Make `HybridSearcher` responsible for text evidence only.
3. Gate old `graph_expand()` behind config or remove it from default search path.
4. Keep Jina rerank only for text chunks.

Verification:

```bash
cd apps/ai-worker && pytest tests/unit/rag/retrieval/test_hybrid_search.py
```

### Phase 2: Add Graph Evidence Models and Context Support

1. Add `GraphEvidence` and optional `GraphPathEvidence`.
2. Extend `build_context()` to accept graph evidence.
3. Keep existing text-only behavior when graph evidence is empty.
4. Update context tests.

Verification:

```bash
cd apps/ai-worker && pytest tests/unit/rag/retrieval/test_context.py
```

### Phase 3: Add Graph Retriever

1. Add `GraphRetriever` with a small protocol similar to `SupportsSearch`.
2. Implement entity matching via Neo4j.
3. Implement one-hop relation retrieval.
4. Convert Neo4j rows to immutable graph evidence objects.
5. Dedupe by `(subject, predicate, object, source_chunk_ids)`.
6. Cap to `rag_graph_top_k`.

Verification:

```bash
cd apps/ai-worker && pytest tests/unit/rag/retrieval/test_graph_retriever.py
```

### Phase 4: Orchestrate Two Lanes in Service

1. Add `SupportsGraphRetrieve` protocol.
2. Inject graph retriever into `RagAnswerService`.
3. Run text and graph lanes independently.
4. Rerank only text chunks.
5. If graph lane fails, mark `graph_status=degraded` and continue with text evidence.
6. Add metadata:

```text
text_candidate_count
graph_evidence_count
graph_status
graph_error_type
reranked_count
context_chunk_count
```

Verification:

```bash
cd apps/ai-worker && pytest tests/unit/rag/retrieval/test_service.py
```

### Phase 5: Prompt and Manual Evaluation

1. Update prompt instructions to distinguish text and graph evidence.
2. Test representative Vietnamese questions:

| Query type | Example | Expected graph benefit |
|---|---|---|
| Requirement | `Hồ sơ xác nhận sinh viên cần giấy tờ gì?` | `REQUIRES` facts. |
| Applicability | `Quy định này áp dụng cho sinh viên nào?` | `APPLIES_TO` facts. |
| Responsibility | `Ai duyệt hồ sơ này?` | `RESPONSIBLE_FOR` facts. |
| Consequence | `Nộp thiếu minh chứng thì sao?` | `VIOLATION_LEADS_TO` facts. |
| Definition | `Trạng thái yêu cầu bổ sung nghĩa là gì?` | `DEFINED_BY` facts. |

## TDD / Test Plan

### Unit tests

| Test file | Coverage |
|---|---|
| `test_graph_retriever.py` | Entity match handling, relation row mapping, scoring, dedupe, top-k cap, empty query behavior. |
| `test_context.py` | Text-only context still works; text+graph context emits stable `[Tn]` and `[Gn]` labels. |
| `test_service.py` | Two-lane orchestration, graph degraded path, graph metadata, text answer still generated. |
| `test_hybrid_search.py` | Text lane remains independent and RRF-based. |

### Integration-style tests

Use a mocked Neo4j driver first. Add real Neo4j tests later only if the project already has infrastructure for it.

### Commands

```bash
cd apps/ai-worker && pytest tests/unit/rag/retrieval/
cd apps/ai-worker && pytest --cov=src --cov-report=term-missing
```

## Risks and Mitigations

| Risk | Severity | Mitigation |
|---|---:|---|
| Graph facts are noisy or extracted incorrectly | High | Keep text evidence primary; add confidence/weight thresholds; cap top-k. |
| Entity matching misses user wording | Medium | Use aliases/normalized names first; add query rewriting later if needed. |
| Dense graph paths create irrelevant context | High | Start with one-hop relations; keep paths disabled by default. |
| LLM overuses graph facts without textual support | Medium | Prompt says text wins on conflict; include source chunk IDs for graph facts. |
| Context becomes too large | Medium | Separate budgets for text chunks and graph facts. |
| Existing answers regress | Medium | Feature flag graph lane and compare representative queries. |
| Cypher performance issues | Medium | Limit top-k/depth, avoid unbounded path search, add query timeout. |

## Non-Goals

- Do not redesign ingestion or KG extraction in this phase.
- Do not add entity embeddings yet.
- Do not change Jina reranker to rerank graph facts.
- Do not expose graph evidence in the public API/UI until citation semantics are decided.
- Do not remove current `graph_expand()` until the dual-lane path is validated.

## Success Criteria

- Text lane still returns reranked citation chunks.
- Graph lane returns structured relationship evidence from `Entity` relationships.
- LLM context contains separate `TEXT EVIDENCE` and `GRAPH EVIDENCE` sections.
- Graph retrieval failure does not fail the whole answer.
- Result metadata shows graph evidence count and graph status.
- Unit tests cover graph DTO mapping, graph retrieval ranking/dedupe, combined context packing, and degraded orchestration.

## Approval Gate

Proceed only after confirming:

- [ ] Implement RRF text lane first or include it as Phase 1 of this work.
- [ ] Use one-hop graph relations before enabling multi-hop paths.
- [ ] Keep text evidence primary when graph and text conflict.
- [ ] Add graph lane behind config flag.
- [ ] Keep existing `graph_expand()` available until dual-lane retrieval is validated.

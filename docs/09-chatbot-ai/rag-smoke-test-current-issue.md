# RAG Smoke Test Current Issue

Date: 2026-05-10

## Smoke test scope

The smoke test called the real RAG core system directly through `RagAnswerService` using the current `apps/ai-worker/.env` configuration. It did not use unit-test mocks.

Covered runtime components:

- Query embedding with `text-embedding-3-large`.
- Neo4j vector search and full-text search.
- Hybrid search fusion.
- Jina reranker.
- Answer generation through `http://localhost:8317/v1` with model `gpt-5.4-mini`.
- Graph retrieval path enabled by config.

## Current data state

Neo4j connection succeeded with the current local database:

| Label/type | Count |
|---|---:|
| `Chunk` | 180 |
| `Entity` | 559 |
| Relationships | 1770 |

## End-to-end RAG result

Smoke query:

```text
Sinh viên cần làm gì để được xét khen thưởng?
```

The system returned a grounded Vietnamese answer with citations from retrieved documents.

Important metadata:

| Field | Value |
|---|---:|
| `candidate_count` | 30 |
| `text_candidate_count` | 30 |
| `reranked_count` | 8 |
| `context_chunk_count` | 3 |
| `graph_evidence_count` | 0 |
| `graph_status` | `success` |
| `rerank_status` | `success` |

Cited documents included:

- `Cong-tac-sinh-vien-tai-Dai-hoc-Quoc-gia-Ha-Noi.pdf.md`
- `Quy dinh khen thuong tai Truong DHCN 2023.pdf.md`

## Current issue

The text retrieval lane is working end-to-end, but the graph retrieval lane does not contribute evidence for natural-language questions like:

```text
Sinh viên cần làm gì để được xét khen thưởng?
```

`graph_status` is still `success`, so the graph retriever is not crashing. The issue is that it returns zero graph evidence for the natural query.

## Root cause observed

`GraphRetriever` currently calls entity matching with the whole stripped query text. The Neo4j entity matcher uses substring matching against entity names, normalized names, and aliases.

This works for short entity-like queries:

| Query | Graph evidence count |
|---|---:|
| `Sinh viên` | 8 |
| `khen thưởng` | 8 |
| `kỷ luật` | 8 |
| `học bổng` | 0 |

But it does not work well for longer natural-language questions, because no entity name contains the full question string.

## Practical impact

For production-style user questions, RAG currently behaves mostly as hybrid text retrieval plus reranking. Graph evidence is available in the database and retriever, but it is underused unless the user query is already close to an entity name.

## Recommended next fix

Improve graph entity retrieval before increasing graph hop depth.

Suggested order:

1. Extract candidate entity phrases from the query, such as noun phrases or keyword spans.
2. Match each candidate phrase against Neo4j entities and aliases.
3. Merge and deduplicate matched entity IDs.
4. Then run relation search from those entities.
5. Keep production graph expansion at 1 hop first; only add 2-hop expansion after entity matching has reliable precision.

## Current recommendation for production

Use 1-hop graph retrieval by default.

Reason:

- Current graph matching precision is the bottleneck, not hop depth.
- 2-hop expansion would add more noise if the seed entities are weak or missing.
- Once entity matching is improved and evaluated, 2-hop can be added selectively for exploratory queries or low-evidence cases.

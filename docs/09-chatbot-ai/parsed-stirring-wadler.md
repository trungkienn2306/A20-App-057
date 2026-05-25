# Plan: Langfuse tracing and production metrics for RAG retrieval

## Context

RAG retrieval currently emits only a single summary trace from `apps/ai-worker/src/rag/retrieval/tracing.py`. That helper delegates to `emit_langfuse_trace_event()`, which intentionally returns early when a Langfuse callback handler exists. RAG retrieval does not run through the LangChain callback config, so this can explain why the user sees no RAG trace even though Langfuse credentials/callbacks are configured.

The goal is to make every RAG query visible in Langfuse with production-grade metrics: total query latency, latency per RAG step, token/cost metrics for embedding and answer generation, retrieval/rerank/context counts, safe error metadata, and no raw document/query/context leakage by default.

## Recommended approach

### 1. Verify Langfuse CLI and current project visibility

Use `langfuse-cli` only for read-only discovery and verification:

- Confirm CLI schema/API access with environment credentials:
  - `npx langfuse-cli api __schema`
  - `npx langfuse-cli api traces --help`
  - `npx langfuse-cli api observations-v2s --help`
  - `npx langfuse-cli api metrics-v2s --help`
- If credentials are missing, ask the user to set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_HOST` in the session or `apps/ai-worker/.env`.
- After implementation, trigger a RAG query and use CLI list/get commands discovered from `--help` to confirm `rag.answer` and child observations exist.

### 2. Add RAG-specific tracing primitives

Modify `apps/ai-worker/src/rag/retrieval/tracing.py` to provide RAG-specific tracing utilities instead of relying only on the fallback generic trace helper.

Add small, testable helpers:

- `RagStepMetric` dataclass: `name`, `status`, `latency_ms`, optional `error_type`, `model`, `usage_details`, `cost_details`, and safe `metadata`.
- `RagTraceMetrics` or equivalent builder for root metadata with `metrics_version: "rag.v1"`.
- Safe payload builders:
  - root input: `query_length`, requested `top_k`, `has_session_id`
  - root output: `answer_length`, `citations_count`, `status`
- Cost helpers:
  - embedding estimated input cost from `embedding_input_cost_per_1m_tokens`
  - answer input/output cost from answer pricing config, falling back to existing ingest pricing if answer-specific fields are unset
- Langfuse observation helpers that swallow/log Langfuse runtime failures so tracing never breaks RAG.

Reuse existing helpers where possible:

- `apps/ai-worker/src/rag/llm/client.py:_extract_token_usage` for LangChain response usage parsing.
- `apps/ai-worker/src/rag/kg/embeddings.py:_rough_token_estimate` for estimated embedding/query token count, or move it to a shared helper if direct import of a private helper is undesirable.
- `apps/ai-worker/src/agents/langfuse_tracing.py:get_langfuse_client`, `maybe_propagate_langfuse_attributes`, and `flush_langfuse`.

### 3. Instrument `RagAnswerService.answer()` with a real trace hierarchy

Modify `apps/ai-worker/src/rag/retrieval/service.py`.

Create a root Langfuse observation/trace directly with `get_langfuse_client().start_as_current_observation(...)` when available:

- name: `rag.answer`
- type: `agent` or `span`
- tags: `rag`, `retrieval`, plus role when present
- session id: `request.session_id or "rag-query"`
- user id: `request.user_id`
- input: safe query metadata only

Wrap each existing step boundary and record both Langfuse child observations and in-memory step metrics:

1. `rag.embed_query` around `self._embeddings.aembed_query(query)`
2. `rag.hybrid_search` around `self._searcher.search(query, embedding=embedding)`
3. `rag.jina_rerank` around `self._reranker.rerank(query, candidates)`
4. `rag.context_pack` around `build_context(...)`
5. `rag.lightrag_generate` around `self._answerer.generate(query, context)`

For each step record:

- `latency_ms`
- `status`: `success`, `degraded`, `skipped`, or `error`
- safe counts: candidates, reranked chunks, selected context chunks, citation count, chars
- model names for embedding/rerank/answer
- usage/cost for embedding and answer generation when available
- `error_type` only, not raw exception text

Keep current router/service behavior unchanged: RAG exceptions still propagate to the router, and Langfuse failures are logged but ignored.

### 4. Preserve fallback behavior without the current visibility bug

Keep `emit_rag_answer_trace(...)` in `apps/ai-worker/src/rag/retrieval/tracing.py`, but use it only as a no-op-safe fallback when the direct observation API cannot be started.

Do not change the generic `emit_langfuse_trace_event()` short-circuit in `apps/ai-worker/src/agents/langfuse_tracing.py` unless tests prove it is safe for existing agent flows. The safer fix is for RAG to use direct Langfuse observations explicitly.

### 5. Capture answer generation token usage

Modify `apps/ai-worker/src/rag/retrieval/lightrag_answer.py`.

Current `LightRagAnswerer.generate()` returns only a string and discards LangChain usage metadata. Change it to expose answer text plus usage safely, for example by adding a result DTO in `apps/ai-worker/src/rag/retrieval/models.py`:

- `GeneratedAnswer.answer`
- `GeneratedAnswer.model`
- `GeneratedAnswer.input_tokens`
- `GeneratedAnswer.output_tokens`
- `GeneratedAnswer.usage_source`

Then update `RagAnswerService` to normalize either a `str` or the new result object if needed for test fakes. This keeps fake answerers simple while production answer generation can populate usage/cost details.

### 6. Add answer pricing config

Modify `apps/ai-worker/src/rag/config.py` to add non-negative fields:

- `answer_input_cost_per_1m_tokens: float = 0.0`
- `answer_output_cost_per_1m_tokens: float = 0.0`

Cost rule:

- Use answer-specific rates if non-zero.
- Otherwise fall back to `ingest_input_cost_per_1m_tokens` and `ingest_output_cost_per_1m_tokens` because current answer model defaults share the same provider/model family.

Do not invent Jina rerank cost unless reliable pricing config exists; record rerank latency and candidate counts now.

### 7. Tests

Update or add tests under `apps/ai-worker/tests/unit/rag/retrieval/`.

Minimum tests:

- Success path creates root `rag.answer` plus child observations for all five steps.
- Regression for current bug: when a Langfuse callback handler exists and direct client exists, RAG still creates direct observations.
- Safe payloads do not include raw query, context text, document content, API keys, or answer body.
- Step metrics include latency and expected counts.
- Answer generation observation receives `model`, `usage_details`, and `cost_details` when fake response usage is present.
- Error path marks root/failed step with `status="error"` and `error_type`, flushes best-effort, and re-raises the original exception.
- No Langfuse configured remains no-op safe and does not break the returned answer.

Also run existing shared tests:

- `apps/ai-worker/tests/unit/test_langfuse_tracing.py`
- `apps/ai-worker/tests/unit/rag/llm/test_metrics.py`
- `apps/ai-worker/tests/unit/rag/kg/test_embeddings.py`

### 8. Verification commands

From `apps/ai-worker` or repo root with the AI worker venv active:

```bash
pytest tests/unit/rag/retrieval tests/unit/test_langfuse_tracing.py tests/unit/rag/llm/test_metrics.py tests/unit/rag/kg/test_embeddings.py
```

Then perform a local smoke query with Langfuse env vars configured and verify via CLI:

```bash
npx langfuse-cli api __schema
npx langfuse-cli api traces --help
npx langfuse-cli api observations-v2s --help
```

Expected Langfuse result:

- Trace/observation named `rag.answer` exists for the query session.
- Child observations exist:
  - `rag.embed_query`
  - `rag.hybrid_search`
  - `rag.jina_rerank`
  - `rag.context_pack`
  - `rag.lightrag_generate`
- Root metadata contains `metrics_version: rag.v1`, total latency, total estimated/actual cost, retrieval counts, and per-step metrics.
- Model observations expose usage/cost where possible.
- No raw query, full context, document text, API keys, or full answer is present in trace payloads.

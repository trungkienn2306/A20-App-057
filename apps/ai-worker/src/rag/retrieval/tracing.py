from __future__ import annotations

import logging
import time
from contextlib import nullcontext
from dataclasses import asdict, dataclass, field
from types import TracebackType
from typing import Any

from src.rag.config import RagSettings

from src.agents.langfuse_tracing import (
    emit_langfuse_trace_event,
    flush_langfuse,
    get_langfuse_client,
    maybe_propagate_langfuse_attributes,
)
from src.rag.kg.embeddings import _rough_token_estimate
from src.rag.retrieval.models import RagAnswerResult, RetrievalQuery

logger = logging.getLogger(__name__)

RAG_STEP_NAMES = [
    "rag.embed_query",
    "rag.hybrid_search",
    "rag.jina_rerank",
    "rag.context_pack",
    "rag.answer_generate",
]


@dataclass(frozen=True, slots=True)
class RagStepMetric:
    name: str
    status: str
    latency_ms: float
    error_type: str | None = None
    model: str | None = None
    usage_details: dict[str, Any] | None = None
    cost_details: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_metadata(self) -> dict[str, Any]:
        data = asdict(self)
        data["latency_ms"] = round(self.latency_ms, 2)
        return {key: value for key, value in data.items() if value is not None}


class RagTraceSession:
    def __init__(
        self,
        *,
        request: RetrievalQuery,
        requested_top_k: int,
        embedding_model: str | None = None,
        embedding_input_cost_per_1m_tokens: float = 0.0,
        answer_input_cost_per_1m_tokens: float = 0.0,
        answer_output_cost_per_1m_tokens: float = 0.0,
    ) -> None:
        self.request = request
        self.thread_id = request.session_id or "rag-query"
        self.requested_top_k = requested_top_k
        self.embedding_model = embedding_model
        self.embedding_input_cost_per_1m_tokens = embedding_input_cost_per_1m_tokens
        self.answer_input_cost_per_1m_tokens = answer_input_cost_per_1m_tokens
        self.answer_output_cost_per_1m_tokens = answer_output_cost_per_1m_tokens
        self.steps: list[RagStepMetric] = []
        self._started_at = time.perf_counter()
        self._observation: Any | None = None
        self._observation_ctx: Any = nullcontext()
        self._propagate_ctx: Any = nullcontext()

    def __enter__(self) -> RagTraceSession:
        tags = ["rag", "retrieval"]
        if self.request.role:
            tags.append(self.request.role)
        self._propagate_ctx = maybe_propagate_langfuse_attributes(
            user_id=self.request.user_id,
            session_id=self.thread_id,
            tags=tags,
        )
        self._propagate_ctx.__enter__()
        client = get_langfuse_client()
        start_observation = getattr(client, "start_as_current_observation", None) if client is not None else None
        if callable(start_observation):
            try:
                self._observation_ctx = start_observation(
                    as_type="agent",
                    name="rag.answer",
                    input=_safe_root_input(self.request, self.requested_top_k),
                    metadata=self._base_metadata(),
                )
                self._observation = self._observation_ctx.__enter__()
            except Exception as exc:  # pragma: no cover - defensive for SDK/runtime variance
                logger.warning("RAG Langfuse root observation init failed: %s", exc)
                self._observation = None
                self._observation_ctx = nullcontext()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            exit_observation = getattr(self._observation_ctx, "__exit__", None)
            if callable(exit_observation):
                exit_observation(exc_type, exc, tb)
        finally:
            exit_propagate = getattr(self._propagate_ctx, "__exit__", None)
            if callable(exit_propagate):
                exit_propagate(exc_type, exc, tb)
            flush_langfuse()

    def step(self, name: str, *, model: str | None = None, metadata: dict[str, Any] | None = None) -> RagStepContext:
        return RagStepContext(self, name=name, model=model, metadata=metadata or {})

    def add_step(self, metric: RagStepMetric) -> None:
        self.steps.append(metric)

    def finish(
        self,
        *,
        result: RagAnswerResult,
        status: str,
        error_type: str | None = None,
    ) -> None:
        latency_ms = (time.perf_counter() - self._started_at) * 1000
        output = _safe_root_output(result, status)
        metadata = self._base_metadata()
        metadata.update(
            {
                "metrics_version": "rag.v1",
                "status": status,
                "latency_ms": round(latency_ms, 2),
                "steps": [step.to_metadata() for step in self.steps],
                "retrieval": {
                    "candidate_count": result.metadata.get("candidate_count", 0),
                    "reranked_count": result.metadata.get("reranked_count", 0),
                    "context_chunk_count": result.metadata.get("context_chunk_count", len(result.citations)),
                    "citations_count": len(result.citations),
                    "rerank_status": result.metadata.get("rerank_status"),
                    "rerank_error_type": result.metadata.get("rerank_error_type"),
                },
                "total_estimated_cost_usd": round(
                    sum((step.cost_details or {}).get("estimated_cost_usd", 0.0) for step in self.steps),
                    8,
                ),
            }
        )
        if error_type:
            metadata["error_type"] = error_type
        self._update_observation(output=output, metadata=metadata)
        if self._observation is None:
            emit_rag_answer_trace(
                request=self.request,
                result=result,
                status=status,
                latency_ms=latency_ms,
                error_type=error_type,
                steps=self.steps,
                requested_top_k=self.requested_top_k,
            )

    def embedding_usage(self, query: str) -> tuple[dict[str, Any], dict[str, Any]]:
        tokens = _rough_token_estimate(query)
        cost = tokens * self.embedding_input_cost_per_1m_tokens / 1_000_000
        usage_details = {"input_tokens": tokens, "total_tokens": tokens, "usage_source": "estimated"}
        cost_details = {
            "input_cost_per_1m_tokens_usd": self.embedding_input_cost_per_1m_tokens,
            "estimated_cost_usd": round(cost, 8),
        }
        return usage_details, cost_details

    def answer_cost(self, *, input_tokens: int, output_tokens: int, usage_source: str) -> tuple[dict[str, Any], dict[str, Any]]:
        estimated_cost = (
            input_tokens * self.answer_input_cost_per_1m_tokens
            + output_tokens * self.answer_output_cost_per_1m_tokens
        ) / 1_000_000
        usage_details = {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "usage_source": usage_source,
        }
        cost_details = {
            "input_cost_per_1m_tokens_usd": self.answer_input_cost_per_1m_tokens,
            "output_cost_per_1m_tokens_usd": self.answer_output_cost_per_1m_tokens,
            "estimated_cost_usd": round(estimated_cost, 8),
        }
        return usage_details, cost_details

    def _base_metadata(self) -> dict[str, Any]:
        metadata: dict[str, Any] = {
            "agent_type": "rag",
            "run_name": "rag.answer",
            "thread_id": self.thread_id,
            "tags": ["rag", "retrieval"],
        }
        if self.request.role:
            metadata["role"] = self.request.role
        return metadata

    def _update_observation(self, **kwargs: Any) -> None:
        update = getattr(self._observation, "update", None)
        if callable(update):
            try:
                update(**kwargs)
            except Exception as exc:  # pragma: no cover - defensive for SDK/runtime variance
                logger.warning("RAG Langfuse observation update failed: %s", exc)


class RagStepContext:
    def __init__(self, trace: RagTraceSession, *, name: str, model: str | None, metadata: dict[str, Any]) -> None:
        self.trace = trace
        self.name = name
        self.model = model
        self.metadata = metadata
        self.usage_details: dict[str, Any] | None = None
        self.cost_details: dict[str, Any] | None = None
        self._started_at = 0.0
        self._observation: Any | None = None
        self._observation_ctx: Any = nullcontext()
        self._recorded = False

    def __enter__(self) -> RagStepContext:
        self._started_at = time.perf_counter()
        client = get_langfuse_client()
        start_observation = getattr(client, "start_as_current_observation", None) if client is not None else None
        if callable(start_observation):
            try:
                self._observation_ctx = start_observation(
                    as_type="span",
                    name=self.name,
                    input=self.metadata,
                    metadata={"thread_id": self.trace.thread_id, "model": self.model, **self.metadata},
                )
                self._observation = self._observation_ctx.__enter__()
            except Exception as exc:  # pragma: no cover - defensive for SDK/runtime variance
                logger.warning("RAG Langfuse step observation init failed (%s): %s", self.name, exc)
                self._observation = None
                self._observation_ctx = nullcontext()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is not None and not self._recorded:
            self.error(exc_type.__name__)
        exit_observation = getattr(self._observation_ctx, "__exit__", None)
        if callable(exit_observation):
            exit_observation(exc_type, exc, tb)

    def success(
        self,
        *,
        metadata: dict[str, Any] | None = None,
        usage_details: dict[str, Any] | None = None,
        cost_details: dict[str, Any] | None = None,
    ) -> None:
        self.usage_details = usage_details
        self.cost_details = cost_details
        merged_metadata = {**self.metadata, **(metadata or {})}
        self._record("success", metadata=merged_metadata)

    def degraded(self, *, error_type: str | None = None, metadata: dict[str, Any] | None = None) -> None:
        merged_metadata = {**self.metadata, **(metadata or {})}
        self._record("degraded", error_type=error_type, metadata=merged_metadata)

    def skipped(self, *, metadata: dict[str, Any] | None = None) -> None:
        merged_metadata = {**self.metadata, **(metadata or {})}
        self._record("skipped", metadata=merged_metadata)

    def error(self, error_type: str) -> None:
        self._record("error", error_type=error_type, metadata=self.metadata)

    def _record(self, status: str, *, error_type: str | None = None, metadata: dict[str, Any]) -> None:
        if self._recorded:
            return
        metric = RagStepMetric(
            name=self.name,
            status=status,
            latency_ms=(time.perf_counter() - self._started_at) * 1000,
            error_type=error_type,
            model=self.model,
            usage_details=self.usage_details,
            cost_details=self.cost_details,
            metadata=metadata,
        )
        self.trace.add_step(metric)
        self._update_observation(metric)
        self._recorded = True

    def _update_observation(self, metric: RagStepMetric) -> None:
        update = getattr(self._observation, "update", None)
        if callable(update):
            try:
                update(
                    output={"status": metric.status, **metric.metadata},
                    metadata=metric.to_metadata() | {"thread_id": self.trace.thread_id},
                )
            except Exception as exc:  # pragma: no cover - defensive for SDK/runtime variance
                logger.warning("RAG Langfuse step observation update failed (%s): %s", self.name, exc)


def answer_pricing(settings: RagSettings) -> tuple[float, float]:
    return (
        _configured_cost(settings, "answer_input_cost_per_1m_tokens", settings.ingest_input_cost_per_1m_tokens),
        _configured_cost(settings, "answer_output_cost_per_1m_tokens", settings.ingest_output_cost_per_1m_tokens),
    )


def _configured_cost(settings: RagSettings, field_name: str, fallback: float) -> float:
    value = float(getattr(settings, field_name))
    if field_name in settings.model_fields_set:
        return value
    return value or fallback


def emit_rag_answer_trace(
    *,
    request: RetrievalQuery,
    result: RagAnswerResult,
    status: str,
    latency_ms: float,
    error_type: str | None = None,
    steps: list[RagStepMetric] | None = None,
    requested_top_k: int | None = None,
) -> None:
    metadata: dict[str, Any] = {
        "metrics_version": "rag.v1",
        "query_length": len(request.query),
        "status": status,
        "latency_ms": round(latency_ms, 2),
        "citations_count": len(result.citations),
        "rerank_status": result.metadata.get("rerank_status"),
        "steps": [step.to_metadata() for step in steps] if steps is not None else RAG_STEP_NAMES,
    }
    if error_type:
        metadata["error_type"] = error_type
    emit_langfuse_trace_event(
        name="rag.answer",
        thread_id=request.session_id or "rag-query",
        user_id=request.user_id,
        agent_type="rag",
        run_name="rag.answer",
        role=request.role,
        input_payload={
            "query_length": len(request.query),
            "top_k": requested_top_k if requested_top_k is not None else request.top_k,
            "has_session_id": bool(request.session_id),
        },
        output_payload=_safe_root_output(result, status),
        metadata=metadata,
    )
    flush_langfuse()


def _safe_root_input(request: RetrievalQuery, requested_top_k: int) -> dict[str, Any]:
    return {"query_length": len(request.query), "top_k": requested_top_k, "has_session_id": bool(request.session_id)}


def _safe_root_output(result: RagAnswerResult, status: str) -> dict[str, Any]:
    return {"answer_length": len(result.answer), "citations_count": len(result.citations), "status": status}

from __future__ import annotations

from contextlib import nullcontext
from typing import Any

import pytest

from src.rag.retrieval import tracing
from src.rag.retrieval.models import GeneratedAnswer, GraphEvidence, PackedContext, RagAnswerResult, RetrievalQuery, RetrievedChunk
from src.rag.retrieval.service import RagAnswerService


class _FakeEmbeddings:
    async def aembed_query(self, text: str) -> list[float]:
        return [0.1, 0.2]


class _FakeSearch:
    async def search(self, query: str, embedding: list[float] | None = None) -> list[RetrievedChunk]:
        return [RetrievedChunk(chunk_id="c1", content="secret-document-body", score=0.9, source="vector")]


class _FakeReranker:
    async def rerank(self, query: str, chunks: list[RetrievedChunk]):
        return type("Result", (), {"chunks": chunks, "status": "success", "error_type": None})()


class _FakeAnswerer:
    async def generate(self, query: str, context: PackedContext) -> str:
        return "Trả lời dựa trên tài liệu [1]."


class _UsageAnswerer:
    async def generate(self, query: str, context: PackedContext) -> GeneratedAnswer:
        return GeneratedAnswer(
            answer="Trả lời dựa trên tài liệu [1].",
            model="answer-model",
            input_tokens=10,
            output_tokens=5,
            usage_source="usage_metadata",
        )


class _FailingSearch:
    async def search(self, query: str, embedding: list[float] | None = None) -> list[RetrievedChunk]:
        raise RuntimeError("database unavailable with secret details")


class _FakeGraphRetriever:
    def __init__(self) -> None:
        self.embedding: list[float] | None = None

    async def retrieve(
        self,
        query: str,
        embedding: list[float] | None = None,
    ) -> list[GraphEvidence]:
        self.embedding = embedding
        return [
            GraphEvidence(
                evidence_id="rel-1",
                subject="Hồ sơ sinh viên",
                predicate="REQUIRES",
                object="Minh chứng hợp lệ",
                relation_type="REQUIRES",
                score=0.8,
                evidence_text="Hồ sơ cần minh chứng hợp lệ.",
                source_chunk_ids=("c1",),
            )
        ]


class _FailingGraphRetriever:
    async def retrieve(
        self,
        query: str,
        embedding: list[float] | None = None,
    ) -> list[GraphEvidence]:
        raise RuntimeError("graph secret details")


class _CapturingAnswerer:
    def __init__(self) -> None:
        self.context: PackedContext | None = None

    async def generate(self, query: str, context: PackedContext) -> str:
        self.context = context
        return "Trả lời dựa trên tài liệu [T1] và quan hệ [G1]."


@pytest.mark.asyncio
async def test_rag_answer_service_returns_answer_with_citations() -> None:
    service = RagAnswerService(
        embeddings=_FakeEmbeddings(),
        searcher=_FakeSearch(),
        reranker=_FakeReranker(),
        answerer=_FakeAnswerer(),
        max_context_chunks=4,
    )

    result = await service.answer(RetrievalQuery(query="học bổng"))

    assert isinstance(result, RagAnswerResult)
    assert result.answer.startswith("Trả lời")
    assert result.citations[0].chunk_id == "c1"
    assert result.metadata["rerank_status"] == "success"


@pytest.mark.asyncio
async def test_rag_answer_service_passes_graph_evidence_into_context() -> None:
    answerer = _CapturingAnswerer()
    graph_retriever = _FakeGraphRetriever()
    service = RagAnswerService(
        embeddings=_FakeEmbeddings(),
        searcher=_FakeSearch(),
        reranker=_FakeReranker(),
        answerer=answerer,
        graph_retriever=graph_retriever,
        max_context_chunks=4,
    )

    result = await service.answer(RetrievalQuery(query="hồ sơ cần gì"))

    assert graph_retriever.embedding == [0.1, 0.2]
    assert answerer.context is not None
    assert "TEXT EVIDENCE:" in answerer.context.text
    assert "GRAPH EVIDENCE:" in answerer.context.text
    assert "[G1] Hồ sơ sinh viên --REQUIRES--> Minh chứng hợp lệ" in answerer.context.text
    assert result.metadata["graph_status"] == "success"
    assert result.metadata["graph_evidence_count"] == 1
    assert result.metadata["text_candidate_count"] == 1


@pytest.mark.asyncio
async def test_rag_answer_service_continues_when_graph_lane_fails() -> None:
    service = RagAnswerService(
        embeddings=_FakeEmbeddings(),
        searcher=_FakeSearch(),
        reranker=_FakeReranker(),
        answerer=_FakeAnswerer(),
        graph_retriever=_FailingGraphRetriever(),
        max_context_chunks=4,
    )

    result = await service.answer(RetrievalQuery(query="hồ sơ cần gì"))

    assert result.answer.startswith("Trả lời")
    assert result.citations[0].chunk_id == "c1"
    assert result.metadata["graph_status"] == "degraded"
    assert result.metadata["graph_error_type"] == "retrieval_error"
    assert result.metadata["graph_evidence_count"] == 0


@pytest.mark.asyncio
async def test_rag_answer_service_creates_single_thread_trace_with_child_steps(monkeypatch) -> None:
    observations: list[_FakeObservation] = []

    class _FakeObservation:
        def __init__(self, kwargs: dict[str, Any]) -> None:
            self.kwargs = kwargs
            self.updates: list[dict[str, Any]] = []

        def __enter__(self) -> _FakeObservation:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def update(self, **kwargs: Any) -> None:
            self.updates.append(kwargs)

    class _FakeClient:
        def start_as_current_observation(self, **kwargs: Any) -> _FakeObservation:
            observation = _FakeObservation(kwargs)
            observations.append(observation)
            return observation

    monkeypatch.setattr(tracing, "get_langfuse_client", lambda: _FakeClient())
    monkeypatch.setattr(tracing, "maybe_propagate_langfuse_attributes", lambda **_kwargs: nullcontext())
    monkeypatch.setattr(tracing, "flush_langfuse", lambda: None)

    service = RagAnswerService(
        embeddings=_FakeEmbeddings(),
        searcher=_FakeSearch(),
        reranker=_FakeReranker(),
        answerer=_UsageAnswerer(),
        max_context_chunks=4,
        embedding_model="embedding-model",
        embedding_input_cost_per_1m_tokens=100.0,
        answer_input_cost_per_1m_tokens=200.0,
        answer_output_cost_per_1m_tokens=300.0,
    )

    result = await service.answer(
        RetrievalQuery(query="học bổng bí mật", session_id="sess-rag-1", user_id="student-1", role="student", top_k=2)
    )

    assert result.answer.startswith("Trả lời")
    assert [observation.kwargs["name"] for observation in observations] == [
        "rag.answer",
        "rag.embed_query",
        "rag.hybrid_search",
        "rag.jina_rerank",
        "rag.context_pack",
        "rag.answer_generate",
    ]
    assert all(observation.kwargs["metadata"]["thread_id"] == "sess-rag-1" for observation in observations)
    assert observations[0].kwargs["input"] == {"query_length": len("học bổng bí mật"), "top_k": 2, "has_session_id": True}
    assert observations[1].kwargs["input"] == {"query_length": len("học bổng bí mật")}
    assert observations[2].kwargs["input"] == {"query_length": len("học bổng bí mật"), "embedding_dimensions": 2}
    assert observations[3].kwargs["input"] == {"candidate_count": 1}
    assert observations[4].kwargs["input"] == {"reranked_count": 1, "max_chunks": 2}
    assert observations[5].kwargs["input"] == {
        "query_length": len("học bổng bí mật"),
        "context_chars": len("[1] c1\nsecret-document-body"),
        "context_chunk_count": 1,
    }
    assert "học bổng bí mật" not in str(observations)
    assert "secret-document-body" not in str(observations)
    assert "Trả lời dựa trên tài liệu" not in str(observations)

    root_update = observations[0].updates[-1]
    assert root_update["output"]["answer_length"] == len(result.answer)
    assert root_update["metadata"]["metrics_version"] == "rag.v1"
    assert root_update["metadata"]["status"] == "success"
    assert root_update["metadata"]["steps"][-1]["usage_details"] == {
        "input_tokens": 10,
        "output_tokens": 5,
        "total_tokens": 15,
        "usage_source": "usage_metadata",
    }
    assert root_update["metadata"]["steps"][-1]["cost_details"]["estimated_cost_usd"] == 0.0035


@pytest.mark.asyncio
async def test_rag_answer_service_uses_sanitized_fallback_when_direct_observation_missing(monkeypatch) -> None:
    emitted: list[dict[str, Any]] = []

    def _capture_emit(**kwargs: Any) -> None:
        emitted.append(kwargs)

    monkeypatch.setattr(tracing, "get_langfuse_client", lambda: None)
    monkeypatch.setattr(tracing, "maybe_propagate_langfuse_attributes", lambda **_kwargs: nullcontext())
    monkeypatch.setattr(tracing, "emit_langfuse_trace_event", _capture_emit)
    monkeypatch.setattr(tracing, "flush_langfuse", lambda: None)

    service = RagAnswerService(
        embeddings=_FakeEmbeddings(),
        searcher=_FakeSearch(),
        reranker=_FakeReranker(),
        answerer=_FakeAnswerer(),
        max_context_chunks=4,
    )

    await service.answer(RetrievalQuery(query="học bổng bí mật", session_id="sess-fallback"))

    assert emitted
    assert emitted[0]["thread_id"] == "sess-fallback"
    assert emitted[0]["metadata"]["metrics_version"] == "rag.v1"
    assert emitted[0]["metadata"]["steps"][0]["name"] == "rag.embed_query"
    assert emitted[0]["input_payload"] == {"query_length": len("học bổng bí mật"), "top_k": 4, "has_session_id": True}
    assert "học bổng bí mật" not in str(emitted)
    assert "secret-document-body" not in str(emitted)
    assert "Trả lời dựa trên tài liệu" not in str(emitted)


@pytest.mark.asyncio
async def test_rag_answer_service_marks_failed_step_and_reraises(monkeypatch) -> None:
    observations: list[Any] = []

    class _FakeObservation:
        def __init__(self, kwargs: dict[str, Any]) -> None:
            self.kwargs = kwargs
            self.updates: list[dict[str, Any]] = []

        def __enter__(self) -> _FakeObservation:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def update(self, **kwargs: Any) -> None:
            self.updates.append(kwargs)

    class _FakeClient:
        def start_as_current_observation(self, **kwargs: Any) -> _FakeObservation:
            observation = _FakeObservation(kwargs)
            observations.append(observation)
            return observation

    monkeypatch.setattr(tracing, "get_langfuse_client", lambda: _FakeClient())
    monkeypatch.setattr(tracing, "maybe_propagate_langfuse_attributes", lambda **_kwargs: nullcontext())
    monkeypatch.setattr(tracing, "flush_langfuse", lambda: None)

    service = RagAnswerService(
        embeddings=_FakeEmbeddings(),
        searcher=_FailingSearch(),
        reranker=_FakeReranker(),
        answerer=_FakeAnswerer(),
        max_context_chunks=4,
    )

    with pytest.raises(RuntimeError):
        await service.answer(RetrievalQuery(query="học bổng", session_id="sess-rag-error"))

    root_update = observations[0].updates[-1]
    assert root_update["metadata"]["status"] == "error"
    assert root_update["metadata"]["error_type"] == "RuntimeError"
    assert root_update["metadata"]["steps"][1]["name"] == "rag.hybrid_search"
    assert root_update["metadata"]["steps"][1]["status"] == "error"
    assert root_update["metadata"]["steps"][1]["error_type"] == "RuntimeError"
    assert "database unavailable" not in str(root_update)

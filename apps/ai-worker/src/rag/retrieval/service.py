from __future__ import annotations

import asyncio
from typing import Protocol

from src.rag.config import RagSettings
from src.rag.kg.embeddings import build_ingest_embeddings
from src.rag.retrieval.answer_generator import build_answer_generator
from src.rag.retrieval.context import build_context
from src.rag.retrieval.graph_retriever import GraphRetriever
from src.rag.retrieval.hybrid_search import HybridSearcher
from src.rag.retrieval.models import GraphEvidence, GeneratedAnswer, PackedContext, RagAnswerResult, RerankResult, RetrievalQuery, RetrievedChunk
from src.rag.retrieval.neo4j_store import Neo4jRetrievalStore
from src.rag.retrieval.reranker import JinaReranker
from src.rag.retrieval.tracing import RagTraceSession, answer_pricing


class SupportsQueryEmbedding(Protocol):
    async def aembed_query(self, text: str) -> list[float]: ...


class SupportsSearch(Protocol):
    async def search(self, query: str, embedding: list[float] | None = None) -> list[RetrievedChunk]: ...


class SupportsRerank(Protocol):
    async def rerank(self, query: str, chunks: list[RetrievedChunk]) -> RerankResult: ...


class SupportsAnswer(Protocol):
    async def generate(self, query: str, context: PackedContext) -> str | GeneratedAnswer: ...


class SupportsGraphRetrieve(Protocol):
    async def retrieve(
        self,
        query: str,
        embedding: list[float] | None = None,
    ) -> list[GraphEvidence]: ...


class RagAnswerService:
    def close(self) -> None:
        for resource in (self._searcher, self._graph_retriever):
            close = getattr(resource, "close", None)
            if callable(close):
                close()

    def __init__(
        self,
        *,
        embeddings: SupportsQueryEmbedding,
        searcher: SupportsSearch,
        reranker: SupportsRerank,
        answerer: SupportsAnswer,
        max_context_chunks: int,
        graph_retriever: SupportsGraphRetrieve | None = None,
        embedding_model: str | None = None,
        embedding_input_cost_per_1m_tokens: float = 0.0,
        answer_input_cost_per_1m_tokens: float = 0.0,
        answer_output_cost_per_1m_tokens: float = 0.0,
    ) -> None:
        self._embeddings = embeddings
        self._searcher = searcher
        self._reranker = reranker
        self._answerer = answerer
        self._graph_retriever = graph_retriever
        self._max_context_chunks = max_context_chunks
        self._embedding_model = embedding_model
        self._embedding_input_cost_per_1m_tokens = embedding_input_cost_per_1m_tokens
        self._answer_input_cost_per_1m_tokens = answer_input_cost_per_1m_tokens
        self._answer_output_cost_per_1m_tokens = answer_output_cost_per_1m_tokens

    async def answer(self, request: RetrievalQuery) -> RagAnswerResult:
        result = RagAnswerResult(answer="", citations=[], metadata={"rerank_status": "skipped"})
        status = "success"
        error_type: str | None = None
        requested_top_k = request.top_k or self._max_context_chunks
        trace = RagTraceSession(
            request=request,
            requested_top_k=requested_top_k,
            embedding_model=self._embedding_model,
            embedding_input_cost_per_1m_tokens=self._embedding_input_cost_per_1m_tokens,
            answer_input_cost_per_1m_tokens=self._answer_input_cost_per_1m_tokens,
            answer_output_cost_per_1m_tokens=self._answer_output_cost_per_1m_tokens,
        )
        with trace:
            try:
                query = request.query.strip()
                if not query:
                    raise ValueError("query must not be empty")
                with trace.step("rag.embed_query", model=self._embedding_model, metadata={"query_length": len(query)}) as step:
                    embedding = await self._embeddings.aembed_query(query)
                    usage_details, cost_details = trace.embedding_usage(query)
                    step.success(
                        metadata={"embedding_dimensions": len(embedding)},
                        usage_details=usage_details,
                        cost_details=cost_details,
                    )
                with trace.step(
                    "rag.hybrid_search",
                    metadata={"query_length": len(query), "embedding_dimensions": len(embedding)},
                ) as step:
                    candidates = await self._searcher.search(query, embedding=embedding)
                    step.success(metadata={"candidate_count": len(candidates)})
                graph_evidence: list[GraphEvidence] = []
                graph_status = "skipped"
                graph_error_type: str | None = None
                if self._graph_retriever is not None:
                    with trace.step("rag.graph_retrieve", metadata={"query_length": len(query)}) as step:
                        try:
                            graph_evidence = await self._graph_retriever.retrieve(query, embedding=embedding)
                            graph_status = "success"
                            step.success(metadata={"graph_evidence_count": len(graph_evidence)})
                        except Exception:
                            graph_status = "degraded"
                            graph_error_type = "retrieval_error"
                            step.degraded(
                                error_type=graph_error_type,
                                metadata={"graph_evidence_count": 0},
                            )
                with trace.step("rag.jina_rerank", metadata={"candidate_count": len(candidates)}) as step:
                    reranked = await self._reranker.rerank(query, candidates)
                    step_status = "success" if reranked.status == "success" else "degraded"
                    step_metadata = {
                        "reranked_count": len(reranked.chunks),
                        "rerank_status": reranked.status,
                    }
                    if step_status == "success":
                        step.success(metadata=step_metadata)
                    else:
                        step.degraded(error_type=reranked.error_type, metadata=step_metadata)
                with trace.step(
                    "rag.context_pack",
                    metadata={"reranked_count": len(reranked.chunks), "max_chunks": requested_top_k},
                ) as step:
                    context = build_context(reranked.chunks, max_chunks=requested_top_k, graph_evidence=graph_evidence)
                    step.success(
                        metadata={
                            "context_chunk_count": len(context.citations),
                            "context_chars": len(context.text),
                            "citations_count": len(context.citations),
                            "graph_evidence_count": len(context.graph_evidence),
                        }
                    )
                with trace.step(
                    "rag.answer_generate",
                    metadata={
                        "query_length": len(query),
                        "context_chars": len(context.text),
                        "context_chunk_count": len(context.citations),
                    },
                ) as step:
                    generated = _normalize_generated_answer(await self._answerer.generate(query, context))
                    usage_details, cost_details = trace.answer_cost(
                        input_tokens=generated.input_tokens,
                        output_tokens=generated.output_tokens,
                        usage_source=generated.usage_source,
                    )
                    step.success(
                        metadata={"answer_length": len(generated.answer), "citations_count": len(context.citations)},
                        usage_details=usage_details,
                        cost_details=cost_details,
                    )
                result = RagAnswerResult(
                    answer=generated.answer,
                    citations=context.citations,
                    metadata={
                        "candidate_count": len(candidates),
                        "text_candidate_count": len(candidates),
                        "reranked_count": len(reranked.chunks),
                        "context_chunk_count": len(context.citations),
                        "graph_evidence_count": len(context.graph_evidence),
                        "graph_status": graph_status,
                        "graph_error_type": graph_error_type,
                        "rerank_status": reranked.status,
                        "rerank_error_type": reranked.error_type,
                    },
                )
                return result
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                status = "error"
                error_type = type(exc).__name__
                raise
            finally:
                trace.finish(result=result, status=status, error_type=error_type)


def _normalize_generated_answer(answer: str | GeneratedAnswer) -> GeneratedAnswer:
    if isinstance(answer, GeneratedAnswer):
        return answer
    return GeneratedAnswer(answer=str(answer))


def build_rag_answer_service(settings: RagSettings | None = None) -> RagAnswerService:
    settings = settings or RagSettings()
    store = Neo4jRetrievalStore.from_settings(settings)
    searcher = HybridSearcher(
        store=store,
        vector_top_k=settings.rag_retrieval_vector_top_k,
        fulltext_top_k=settings.rag_retrieval_fulltext_top_k,
    )
    graph_retriever = (
        GraphRetriever(store=store, top_k=settings.rag_graph_top_k, entity_top_k=settings.rag_graph_entity_top_k)
        if settings.rag_graph_retrieval_enabled
        else None
    )
    reranker = JinaReranker(
        api_key=settings.jina_rerank_api_key,
        model=settings.jina_rerank_model,
        base_url=settings.jina_rerank_base_url,
        top_n=settings.jina_rerank_top_n,
        timeout_seconds=settings.jina_rerank_timeout_seconds,
    )
    answer_input_cost, answer_output_cost = answer_pricing(settings)
    return RagAnswerService(
        embeddings=build_ingest_embeddings(settings),
        searcher=searcher,
        reranker=reranker,
        answerer=build_answer_generator(settings),
        max_context_chunks=settings.rag_context_max_chunks,
        graph_retriever=graph_retriever,
        embedding_model=settings.embedding_model,
        embedding_input_cost_per_1m_tokens=settings.embedding_input_cost_per_1m_tokens,
        answer_input_cost_per_1m_tokens=answer_input_cost,
        answer_output_cost_per_1m_tokens=answer_output_cost,
    )

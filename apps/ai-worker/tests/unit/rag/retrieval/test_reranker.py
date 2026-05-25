from __future__ import annotations

import httpx
import pytest

from src.rag.retrieval.models import RetrievedChunk
from src.rag.retrieval.reranker import JinaReranker


class _MockTransport(httpx.AsyncBaseTransport):
    def __init__(self, response: httpx.Response | Exception) -> None:
        self.response = response
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


@pytest.mark.asyncio
async def test_jina_reranker_orders_candidates_by_response_score() -> None:
    transport = _MockTransport(
        httpx.Response(
            200,
            json={
                "results": [
                    {"index": 1, "relevance_score": 0.95},
                    {"index": 0, "relevance_score": 0.4},
                ]
            },
        )
    )
    async with httpx.AsyncClient(transport=transport) as client:
        reranker = JinaReranker(
            api_key="jina_test",
            model="jina-reranker-v3",
            base_url="https://api.jina.ai/v1/rerank",
            top_n=2,
            timeout_seconds=5,
            client=client,
        )
        chunks = [
            RetrievedChunk(chunk_id="a", content="alpha", score=0.1, source="vector"),
            RetrievedChunk(chunk_id="b", content="beta", score=0.2, source="fulltext"),
        ]

        result = await reranker.rerank("query", chunks)

    assert [chunk.chunk_id for chunk in result.chunks] == ["b", "a"]
    assert result.status == "success"
    assert transport.requests[0].headers["authorization"] == "Bearer jina_test"


@pytest.mark.asyncio
async def test_jina_reranker_falls_back_on_network_error() -> None:
    transport = _MockTransport(httpx.TimeoutException("timeout"))
    async with httpx.AsyncClient(transport=transport) as client:
        reranker = JinaReranker(
            api_key="jina_test",
            model="jina-reranker-v3",
            base_url="https://api.jina.ai/v1/rerank",
            top_n=2,
            timeout_seconds=5,
            client=client,
        )
        chunks = [RetrievedChunk(chunk_id="a", content="alpha", score=0.1, source="vector")]

        result = await reranker.rerank("query", chunks)

    assert result.status == "degraded"
    assert result.chunks == chunks

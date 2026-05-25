from __future__ import annotations

import pytest

from src.rag.retrieval.hybrid_search import HybridSearcher
from src.rag.retrieval.models import RetrievedChunk


class _FakeTextStore:
    def __init__(self, *, vector_chunks: list[RetrievedChunk], fulltext_chunks: list[RetrievedChunk]) -> None:
        self.vector_chunks = vector_chunks
        self.fulltext_chunks = fulltext_chunks

    async def vector_search(self, embedding: list[float], top_k: int) -> list[RetrievedChunk]:
        return self.vector_chunks[:top_k]

    async def fulltext_search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        return self.fulltext_chunks[:top_k]

    def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_hybrid_searcher_uses_rrf_to_fuse_vector_and_fulltext_results() -> None:
    searcher = HybridSearcher(
        store=_FakeTextStore(
            vector_chunks=[
                _chunk("c1", score=0.9, source="vector"),
                _chunk("c2", score=0.8, source="vector"),
            ],
            fulltext_chunks=[
                _chunk("c2", score=100.0, source="fulltext"),
                _chunk("c3", score=90.0, source="fulltext"),
            ],
        ),
        vector_top_k=10,
        fulltext_top_k=10,
    )

    chunks = await searcher.search("hồ sơ", embedding=[0.1, 0.2])

    assert [chunk.chunk_id for chunk in chunks] == ["c2", "c1", "c3"]
    assert chunks[0].source == "fulltext+vector"
    assert chunks[0].score == pytest.approx((1 / 62) + (1 / 61))


@pytest.mark.asyncio
async def test_hybrid_searcher_rrf_is_rank_based_not_raw_score_based() -> None:
    searcher = HybridSearcher(
        store=_FakeTextStore(
            vector_chunks=[
                _chunk("shared", score=0.1, source="vector"),
                _chunk("vector-only", score=0.09, source="vector"),
            ],
            fulltext_chunks=[
                _chunk("fulltext-only", score=1_000_000.0, source="fulltext"),
                _chunk("shared", score=1.0, source="fulltext"),
            ],
        ),
        vector_top_k=10,
        fulltext_top_k=10,
    )

    chunks = await searcher.search("hồ sơ", embedding=[0.1, 0.2])

    assert chunks[0].chunk_id == "shared"
    assert chunks[0].score < 1.0


def _chunk(chunk_id: str, *, score: float, source: str) -> RetrievedChunk:
    return RetrievedChunk(chunk_id=chunk_id, content=f"content-{chunk_id}", score=score, source=source)

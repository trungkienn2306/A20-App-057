from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Protocol

from src.rag.retrieval.models import RetrievedChunk
from src.rag.retrieval.neo4j_store import Neo4jRetrievalStore

RRF_K = 60


class HybridSearchEmbeddings(Protocol):
    async def aembed_query(self, text: str) -> list[float]: ...


class HybridSearcher:
    def __init__(
        self,
        *,
        store: Neo4jRetrievalStore,
        vector_top_k: int,
        fulltext_top_k: int,
    ) -> None:
        self._store = store
        self._vector_top_k = vector_top_k
        self._fulltext_top_k = fulltext_top_k

    def close(self) -> None:
        self._store.close()

    async def search(self, query: str, embedding: list[float] | None = None) -> list[RetrievedChunk]:
        vector_task = self._store.vector_search(embedding or [], self._vector_top_k)
        fulltext_task = self._store.fulltext_search(query, self._fulltext_top_k)
        vector_chunks, fulltext_chunks = await asyncio.gather(vector_task, fulltext_task)
        return fuse_candidates_with_rrf(vector_chunks=vector_chunks, fulltext_chunks=fulltext_chunks)


def fuse_candidates_with_rrf(
    *, vector_chunks: list[RetrievedChunk], fulltext_chunks: list[RetrievedChunk]
) -> list[RetrievedChunk]:
    best_by_id: dict[str, RetrievedChunk] = {}
    raw_scores_by_id: dict[str, float] = {}
    rrf_scores_by_id: dict[str, float] = defaultdict(float)
    sources_by_id: dict[str, set[str]] = defaultdict(set)
    for chunks in (vector_chunks, fulltext_chunks):
        for rank, chunk in enumerate(chunks, start=1):
            if not chunk.chunk_id:
                continue
            sources_by_id[chunk.chunk_id].add(chunk.source)
            rrf_scores_by_id[chunk.chunk_id] += 1 / (RRF_K + rank)
            previous_score = raw_scores_by_id.get(chunk.chunk_id)
            if previous_score is None or chunk.score > previous_score:
                raw_scores_by_id[chunk.chunk_id] = chunk.score
                best_by_id[chunk.chunk_id] = chunk
    fused = [
        chunk.with_score(rrf_scores_by_id[chunk_id], source="+".join(sorted(sources_by_id[chunk_id])))
        for chunk_id, chunk in best_by_id.items()
    ]
    return sorted(fused, key=lambda chunk: (-chunk.score, -raw_scores_by_id[chunk.chunk_id], chunk.chunk_id))

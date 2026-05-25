from __future__ import annotations

from typing import Any

import pytest

from src.rag.retrieval.graph_retriever import GraphRetriever
from src.rag.retrieval.models import GraphEvidence


class _FakeGraphStore:
    def __init__(
        self,
        *,
        entity_ids: list[str] | None = None,
        semantic_entity_ids: list[str] | None = None,
        rows: list[dict[str, Any]] | None = None,
    ) -> None:
        self.entity_ids = entity_ids or []
        self.semantic_entity_ids = semantic_entity_ids or []
        self.rows = rows or []
        self.relation_call_count = 0
        self.relation_entity_ids: list[str] = []

    async def match_entities(self, query: str, top_k: int) -> list[str]:
        return self.entity_ids[:top_k]

    async def semantic_match_entities(self, embedding: list[float], top_k: int) -> list[str]:
        return self.semantic_entity_ids[:top_k]

    async def relation_search(self, entity_ids: list[str], top_k: int) -> list[dict[str, Any]]:
        self.relation_call_count += 1
        self.relation_entity_ids = entity_ids
        return self.rows[:top_k]


@pytest.mark.asyncio
async def test_graph_retriever_maps_relation_rows_to_graph_evidence() -> None:
    store = _FakeGraphStore(
        entity_ids=["entity-1"],
        rows=[
            {
                "source": {"entity_id": "entity-1", "name": "Hồ sơ sinh viên"},
                "target": {"entity_id": "entity-2", "name": "Minh chứng hợp lệ"},
                "relation": {
                    "relation_type": "REQUIRES",
                    "description": "Điều kiện hồ sơ",
                    "evidence_text": "Hồ sơ cần minh chứng hợp lệ.",
                    "source_chunk_ids": ["chunk-1"],
                    "confidence": 0.75,
                    "weight": 0.8,
                },
            }
        ],
    )
    retriever = GraphRetriever(store=store, top_k=3)

    evidence = await retriever.retrieve("hồ sơ cần gì")

    assert evidence == [
        GraphEvidence(
            evidence_id="entity-1:REQUIRES:entity-2:chunk-1",
            subject="Hồ sơ sinh viên",
            predicate="REQUIRES",
            object="Minh chứng hợp lệ",
            score=0.6,
            relation_type="REQUIRES",
            description="Điều kiện hồ sơ",
            evidence_text="Hồ sơ cần minh chứng hợp lệ.",
            source_entity_ids=("entity-1", "entity-2"),
            source_chunk_ids=("chunk-1",),
            confidence=0.75,
        )
    ]


@pytest.mark.asyncio
async def test_graph_retriever_ranks_dedupes_and_caps_results() -> None:
    rows = [
        _row("a", "A", "REQUIRES", "b", "B", confidence=0.6, weight=0.5, chunks=["c1"]),
        _row("a", "A", "REQUIRES", "b", "B", confidence=0.9, weight=0.9, chunks=["c1"]),
        _row("a", "A", "APPLIES_TO", "c", "C", confidence=0.8, weight=0.8, chunks=["c2"]),
        _row("a", "A", "DEFINED_BY", "d", "D", confidence=0.7, weight=0.7, chunks=["c3"]),
    ]
    retriever = GraphRetriever(store=_FakeGraphStore(entity_ids=["a"], rows=rows), top_k=2)

    evidence = await retriever.retrieve("A cần B")

    assert [item.evidence_id for item in evidence] == ["a:REQUIRES:b:c1", "a:APPLIES_TO:c:c2"]
    assert [item.score for item in evidence] == [0.81, 0.64]


@pytest.mark.asyncio
async def test_graph_retriever_prefers_semantic_entities_before_lexical_entities() -> None:
    store = _FakeGraphStore(
        entity_ids=["lexical-1", "shared-1"],
        semantic_entity_ids=["semantic-1", "shared-1"],
        rows=[_row("semantic-1", "A", "REQUIRES", "b", "B", confidence=1, weight=1, chunks=[])],
    )
    retriever = GraphRetriever(store=store, top_k=3, entity_top_k=4)

    await retriever.retrieve("A cần B", embedding=[0.1, 0.2])

    assert store.relation_entity_ids == ["semantic-1", "shared-1", "lexical-1"]


@pytest.mark.asyncio
async def test_graph_retriever_uses_lexical_entities_when_embedding_is_missing() -> None:
    store = _FakeGraphStore(
        entity_ids=["lexical-1"],
        semantic_entity_ids=["semantic-1"],
        rows=[_row("lexical-1", "A", "REQUIRES", "b", "B", confidence=1, weight=1, chunks=[])],
    )
    retriever = GraphRetriever(store=store, top_k=3)

    await retriever.retrieve("A cần B")

    assert store.relation_entity_ids == ["lexical-1"]


@pytest.mark.asyncio
async def test_graph_retriever_returns_empty_when_no_entity_matches() -> None:
    retriever = GraphRetriever(store=_FakeGraphStore(entity_ids=[], semantic_entity_ids=[], rows=[]), top_k=3)

    evidence = await retriever.retrieve("không có entity", embedding=[0.1, 0.2])

    assert evidence == []


@pytest.mark.asyncio
async def test_graph_retriever_honors_zero_entity_top_k() -> None:
    store = _FakeGraphStore(entity_ids=["entity-1"], rows=[_row("a", "A", "REQUIRES", "b", "B", confidence=1, weight=1, chunks=[])])
    retriever = GraphRetriever(store=store, top_k=3, entity_top_k=0)

    evidence = await retriever.retrieve("A cần B")

    assert evidence == []
    assert store.relation_call_count == 0


def _row(
    source_id: str,
    source_name: str,
    relation_type: str,
    target_id: str,
    target_name: str,
    *,
    confidence: float,
    weight: float,
    chunks: list[str],
) -> dict[str, Any]:
    return {
        "source": {"entity_id": source_id, "name": source_name},
        "target": {"entity_id": target_id, "name": target_name},
        "relation": {
            "relation_type": relation_type,
            "description": "",
            "evidence_text": "",
            "source_chunk_ids": chunks,
            "confidence": confidence,
            "weight": weight,
        },
    }

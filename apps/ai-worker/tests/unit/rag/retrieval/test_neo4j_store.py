from __future__ import annotations

import pytest

from src.rag.retrieval.neo4j_store import Neo4jRetrievalStore


class FakeResult:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows

    def data(self) -> list[dict]:
        return self.rows


class FakeSession:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.query = ""
        self.params: dict = {}

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        return None

    def run(self, query: str, **params) -> FakeResult:
        self.query = query
        self.params = params
        return FakeResult(self.rows)


class FakeDriver:
    def __init__(self, rows: list[dict]) -> None:
        self.session_instance = FakeSession(rows)
        self.session_call_count = 0

    def session(self) -> FakeSession:
        self.session_call_count += 1
        return self.session_instance


@pytest.mark.asyncio
async def test_semantic_match_entities_returns_empty_for_invalid_inputs() -> None:
    driver = FakeDriver([{"entity_id": "entity-1"}])
    store = Neo4jRetrievalStore(driver)

    assert await store.semantic_match_entities([], 3) == []
    assert await store.semantic_match_entities([0.1, 0.2], 0) == []
    assert driver.session_call_count == 0


@pytest.mark.asyncio
async def test_semantic_match_entities_queries_entity_vector_index() -> None:
    driver = FakeDriver([
        {"entity_id": "entity-1", "score": 0.9},
        {"entity_id": None, "score": 0.8},
        {"entity_id": "entity-2", "score": 0.7},
    ])
    store = Neo4jRetrievalStore(driver)

    entity_ids = await store.semantic_match_entities([0.1, 0.2], 5)

    assert entity_ids == ["entity-1", "entity-2"]
    assert "VECTOR INDEX entity_embedding" in driver.session_instance.query
    assert driver.session_instance.params == {"embedding": [0.1, 0.2], "top_k": 5}

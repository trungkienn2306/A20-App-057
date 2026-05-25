from __future__ import annotations

from src.rag.kg.neo4j_constraints import setup_indexes


class FakeSession:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def __enter__(self) -> FakeSession:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        return None

    def run(self, query: str) -> None:
        self.queries.append(query)


class FakeDriver:
    def __init__(self) -> None:
        self.session_instance = FakeSession()

    def session(self) -> FakeSession:
        return self.session_instance


def test_setup_indexes_rejects_invalid_embedding_dimension() -> None:
    driver = FakeDriver()

    try:
        setup_indexes(driver, embedding_dimension=0)
    except ValueError as exc:
        assert "embedding_dimension" in str(exc)
    else:
        raise AssertionError("Expected ValueError")


def test_setup_indexes_uses_configured_embedding_dimension() -> None:
    driver = FakeDriver()

    setup_indexes(driver, embedding_dimension=1536)

    vector_queries = [query for query in driver.session_instance.queries if "CREATE VECTOR INDEX" in query]
    assert len(vector_queries) == 2
    assert all("`vector.dimensions`: 1536" in query for query in vector_queries)
    assert any("CREATE VECTOR INDEX chunk_embedding" in query for query in vector_queries)
    assert any("CREATE VECTOR INDEX entity_embedding" in query for query in vector_queries)

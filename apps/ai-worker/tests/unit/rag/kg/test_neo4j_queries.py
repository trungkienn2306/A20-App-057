from __future__ import annotations

from src.rag.kg.neo4j_queries import validate_document_counts


class FakeResult:
    def single(self) -> dict[str, int]:
        return {
            "documents": 1,
            "chunks": 4,
            "tables": 0,
            "entities": 12,
            "relations": 8,
        }


class FakeSession:
    def __init__(self) -> None:
        self.query = ""

    def __enter__(self) -> FakeSession:
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        return None

    def run(self, query: str, **kwargs) -> FakeResult:
        self.query = query
        return FakeResult()


class FakeDriver:
    def __init__(self) -> None:
        self.session_instance = FakeSession()

    def session(self) -> FakeSession:
        return self.session_instance


def test_validate_document_counts_filters_relations_by_chunk_evidence() -> None:
    driver = FakeDriver()

    validate_document_counts(driver, "doc_1")

    assert "mentioned_chunk.doc_id = $doc_id" in driver.session_instance.query
    assert "r.doc_id = $doc_id" in driver.session_instance.query
    assert "type(r) IN $semantic_relation_types" in driver.session_instance.query

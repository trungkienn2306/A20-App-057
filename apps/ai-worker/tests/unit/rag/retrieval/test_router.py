from __future__ import annotations

from fastapi.testclient import TestClient

from src.main import create_app
from src.rag.retrieval.models import Citation, RagAnswerResult
from src.rag.retrieval.router import check_rag_rate_limit, get_rag_answer_service


class _FakeService:
    async def answer(self, request):
        return RagAnswerResult(
            answer="Câu trả lời [1].",
            citations=[
                Citation(
                    chunk_id="c1",
                    document_name="Doc",
                    legal_path="Mục",
                    page_start=1,
                    page_end=1,
                )
            ],
            metadata={"rerank_status": "success"},
        )


class _ValueErrorService:
    async def answer(self, request):
        raise ValueError("internal validation details")


class _UnavailableService:
    async def answer(self, request):
        raise RuntimeError("neo4j unavailable")


def _client_with_service(service: object) -> TestClient:
    app = create_app()
    app.dependency_overrides[check_rag_rate_limit] = lambda: {"id": "u1", "role": "student"}
    app.dependency_overrides[get_rag_answer_service] = lambda: service
    return TestClient(app)


def test_rag_query_endpoint_returns_answer() -> None:
    client = _client_with_service(_FakeService())

    response = client.post("/api/v1/rag/query", json={"query": "học bổng"}, headers={"Authorization": "Bearer token"})

    assert response.status_code == 200
    assert response.json()["answer"] == "Câu trả lời [1]."
    assert response.json()["citations"][0]["chunk_id"] == "c1"


def test_rag_query_endpoint_hides_value_error_details() -> None:
    client = _client_with_service(_ValueErrorService())

    response = client.post("/api/v1/rag/query", json={"query": "học bổng"}, headers={"Authorization": "Bearer token"})

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid RAG query request"


def test_rag_query_endpoint_maps_unavailable_service() -> None:
    client = _client_with_service(_UnavailableService())

    response = client.post("/api/v1/rag/query", json={"query": "học bổng"}, headers={"Authorization": "Bearer token"})

    assert response.status_code == 503
    assert response.json()["detail"] == "RAG query service unavailable"


def test_rag_query_endpoint_rejects_invalid_top_k() -> None:
    client = _client_with_service(_FakeService())

    response = client.post("/api/v1/rag/query", json={"query": "học bổng", "top_k": 21}, headers={"Authorization": "Bearer token"})

    assert response.status_code == 422

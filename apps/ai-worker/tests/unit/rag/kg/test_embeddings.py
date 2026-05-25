from __future__ import annotations

import pytest

from src.rag.kg.embeddings import (
    IngestEmbeddingMetrics,
    build_entity_embedding_text,
    embed_chunk_vectors,
    embed_text_vectors,
    validate_ingest_base_url,
)
from src.rag.kg.schema import CanonicalKG, Chunk, SourceDocument


class FakeEmbeddingClient:
    def __init__(self, vectors: list[list[float]]) -> None:
        self.vectors = vectors
        self.calls: list[list[str]] = []
        self.offset = 0

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        start = self.offset
        self.offset += len(texts)
        return self.vectors[start : start + len(texts)]


class FailingEmbeddingClient:
    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("429")


def test_build_entity_embedding_text_includes_entity_and_relation_context() -> None:
    text = build_entity_embedding_text(
        {
            "name": "Khen thưởng",
            "normalized_name": "khen thuong",
            "entity_type": "policy_topic",
            "aliases": ["thi đua", "commendation"],
            "description": "Quy định về khen thưởng sinh viên.",
        },
        [
            {
                "relation_type": "REQUIRES",
                "description": "Sinh viên phải đạt điều kiện rèn luyện.",
                "keywords": ["điều kiện", "rèn luyện"],
                "evidence_text": "Điểm rèn luyện là một tiêu chí.",
            }
        ],
    )

    assert "Name: Khen thưởng" in text
    assert "Aliases: thi đua; commendation" in text
    assert "Description: Quy định về khen thưởng sinh viên." in text
    assert "- REQUIRES | Sinh viên phải đạt điều kiện rèn luyện." in text
    assert "điều kiện; rèn luyện" in text


def test_build_entity_embedding_text_truncates_to_max_chars() -> None:
    text = build_entity_embedding_text(
        {"name": "Khen thưởng", "description": "x" * 200},
        max_chars=80,
    )

    assert len(text) <= 80
    assert text.startswith("Name: Khen thưởng")


def test_build_entity_embedding_text_rejects_negative_relation_limit() -> None:
    with pytest.raises(ValueError, match="relation_limit"):
        build_entity_embedding_text({"name": "Khen thưởng"}, relation_limit=-1)


@pytest.mark.asyncio
async def test_embed_text_vectors_batches_and_validates_vectors() -> None:
    client = FakeEmbeddingClient([[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]])

    vectors = await embed_text_vectors(["một", "hai", "ba"], client, embedding_dimension=2, batch_size=2)

    assert client.calls == [["một", "hai"], ["ba"]]
    assert vectors == [(0.1, 0.2), (0.3, 0.4), (0.5, 0.6)]


@pytest.mark.asyncio
async def test_embed_chunk_vectors_uses_embedding_text() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Nội dung",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="hash",
                embedding_text="Điều 1\nTóm tắt\nNội dung",
            ),
        ),
    )
    client = FakeEmbeddingClient([[0.1, 0.2, 0.3]])

    enriched = await embed_chunk_vectors(kg, client, embedding_dimension=3)

    assert client.calls == [["Điều 1\nTóm tắt\nNội dung"]]
    assert enriched.chunks[0].embedding == (0.1, 0.2, 0.3)
    assert kg.chunks[0].embedding == ()


@pytest.mark.asyncio
async def test_embed_chunk_vectors_batches_requests() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk("chunk_1", "doc_1", "Một", "Điều 1", 1, 1, "hash_1"),
            Chunk("chunk_2", "doc_1", "Hai", "Điều 2", 1, 1, "hash_2"),
            Chunk("chunk_3", "doc_1", "Ba", "Điều 3", 1, 1, "hash_3"),
        ),
    )
    client = FakeEmbeddingClient([[0.1], [0.2], [0.3]])

    enriched = await embed_chunk_vectors(kg, client, embedding_dimension=1, batch_size=2)

    assert client.calls == [["Điều 1\nMột", "Điều 2\nHai"], ["Điều 3\nBa"]]
    assert [chunk.embedding for chunk in enriched.chunks] == [(0.1,), (0.2,), (0.3,)]


@pytest.mark.asyncio
async def test_embed_chunk_vectors_rejects_invalid_batch_size() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(),
    )

    with pytest.raises(ValueError, match="embedding batch size"):
        await embed_chunk_vectors(kg, FakeEmbeddingClient([]), embedding_dimension=3, batch_size=0)


def test_validate_ingest_base_url_allows_https_and_localhost() -> None:
    validate_ingest_base_url("https://api.example.com/v1")
    validate_ingest_base_url("http://localhost:8317/v1")
    validate_ingest_base_url("http://127.0.0.1:8317/v1")


def test_validate_ingest_base_url_rejects_insecure_remote_url() -> None:
    with pytest.raises(ValueError, match="HTTPS or localhost"):
        validate_ingest_base_url("http://example.com/v1")


@pytest.mark.asyncio
async def test_embed_chunk_vectors_rejects_wrong_vector_count() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk("chunk_1", "doc_1", "Nội dung", "Điều 1", 1, 1, "hash"),
        ),
    )

    with pytest.raises(ValueError, match="Embedding count mismatch"):
        await embed_chunk_vectors(kg, FakeEmbeddingClient([]), embedding_dimension=3)


@pytest.mark.asyncio
async def test_embed_chunk_vectors_rejects_wrong_dimension() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk("chunk_1", "doc_1", "Nội dung", "Điều 1", 1, 1, "hash"),
        ),
    )

    with pytest.raises(ValueError, match="Embedding dimension mismatch"):
        await embed_chunk_vectors(kg, FakeEmbeddingClient([[0.1, 0.2]]), embedding_dimension=3)


@pytest.mark.asyncio
async def test_embed_chunk_vectors_records_embedding_metrics() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk("chunk_1", "doc_1", "Một", "Điều 1", 1, 1, "hash_1"),
            Chunk("chunk_2", "doc_1", "Hai", "Điều 2", 1, 1, "hash_2"),
            Chunk("chunk_3", "doc_1", "Ba", "Điều 3", 1, 1, "hash_3"),
        ),
    )
    metrics = IngestEmbeddingMetrics()

    await embed_chunk_vectors(
        kg,
        FakeEmbeddingClient([[0.1], [0.2], [0.3]]),
        embedding_dimension=1,
        batch_size=2,
        metrics=metrics,
    )

    report = metrics.to_report(input_cost_per_1m_tokens=0.13)
    assert report["requests_total"] == 2
    assert report["requests_failed"] == 0
    assert report["input_texts"] == 3
    assert report["estimated_input_tokens"] > 0
    assert report["estimated_cost_usd"] > 0


@pytest.mark.asyncio
async def test_embed_chunk_vectors_records_failed_embedding_batch() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk("chunk_1", "doc_1", "Một", "Điều 1", 1, 1, "hash_1"),
        ),
    )
    metrics = IngestEmbeddingMetrics()

    with pytest.raises(ValueError, match="Embedding request failed"):
        await embed_chunk_vectors(
            kg,
            FailingEmbeddingClient(),
            embedding_dimension=1,
            metrics=metrics,
        )

    report = metrics.to_report(input_cost_per_1m_tokens=0.13)
    assert report["requests_total"] == 1
    assert report["requests_failed"] == 1
    assert report["request_error_rate"] == 1.0
    assert report["errors"]["RuntimeError"] == 1

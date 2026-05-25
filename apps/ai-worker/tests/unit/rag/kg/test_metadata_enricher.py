from __future__ import annotations

import json

import pytest

from src.rag.kg.metadata_enricher import enrich_metadata
from src.rag.kg.schema import CanonicalKG, Chunk, SourceDocument


class FakeLLM:
    def __init__(self, response: dict) -> None:
        self.response = response
        self.prompts: list[str] = []

    async def ainvoke(self, prompt: str):
        self.prompts.append(prompt)
        return type("Message", (), {"content": json.dumps(self.response, ensure_ascii=False)})()


@pytest.mark.asyncio
async def test_enrich_metadata_updates_document_and_chunks() -> None:
    kg = CanonicalKG(
        document=SourceDocument(
            doc_id="doc_1",
            document_name="quy-dinh.md",
            source_path="data/UET_DOC/quy-dinh.md",
            content_hash="hash",
        ),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Sinh viên được khen thưởng cấp trường.",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="chunk_hash",
            ),
        ),
    )
    llm = FakeLLM(
        {
            "document": {
                "document_type": "quy_dinh",
                "scope": "khen_thuong",
                "issuer": "Trường Đại học Công nghệ",
                "evidence_text": "Quy định khen thưởng",
                "confidence": 0.9,
            },
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "chunk_type": "requirement",
                    "audience": ["student"],
                    "topics": ["khen thưởng"],
                    "keywords": ["sinh viên", "khen thưởng"],
                    "summary": "Quy định về khen thưởng sinh viên.",
                    "evidence_text": "Sinh viên được khen thưởng cấp trường.",
                    "confidence": 0.95,
                }
            ],
        }
    )

    enriched = await enrich_metadata(kg, llm)

    assert enriched.document.document_type == "quy_dinh"
    assert enriched.document.issuer == "Trường Đại học Công nghệ"
    assert enriched.chunks[0].keywords == ("sinh viên", "khen thưởng")
    assert enriched.chunks[0].metadata["summary"] == "Quy định về khen thưởng sinh viên."
    assert enriched.chunks[0].metadata["confidence"] == 0.95


@pytest.mark.asyncio
async def test_enrich_metadata_rejects_non_list_chunk_audience() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Sinh viên được khen thưởng.",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="chunk_hash",
            ),
        ),
    )
    llm = FakeLLM(
        {
            "document": {
                "document_type": "quy_dinh",
                "issuer": "Trường Đại học Công nghệ",
                "evidence_text": "Quy định khen thưởng",
                "confidence": 0.9,
            },
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "chunk_type": "requirement",
                    "audience": "student",
                    "topics": ["khen thưởng"],
                    "keywords": [],
                    "summary": "Quy định về khen thưởng.",
                    "evidence_text": "Sinh viên được khen thưởng.",
                    "confidence": 0.95,
                }
            ],
        }
    )

    with pytest.raises(ValueError, match="audience"):
        await enrich_metadata(kg, llm)


@pytest.mark.asyncio
async def test_enrich_metadata_rejects_non_string_chunk_topics() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Sinh viên được khen thưởng.",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="chunk_hash",
            ),
        ),
    )
    llm = FakeLLM(
        {
            "document": {
                "document_type": "quy_dinh",
                "issuer": "Trường Đại học Công nghệ",
                "evidence_text": "Quy định khen thưởng",
                "confidence": 0.9,
            },
            "chunks": [
                {
                    "chunk_id": "chunk_1",
                    "chunk_type": "requirement",
                    "audience": ["student"],
                    "topics": [123],
                    "keywords": [],
                    "summary": "Quy định về khen thưởng.",
                    "evidence_text": "Sinh viên được khen thưởng.",
                    "confidence": 0.95,
                }
            ],
        }
    )

    with pytest.raises(ValueError, match="topics"):
        await enrich_metadata(kg, llm)


@pytest.mark.asyncio
async def test_enrich_metadata_rejects_missing_evidence() -> None:
    kg = CanonicalKG(
        document=SourceDocument(
            doc_id="doc_1",
            document_name="doc.md",
            source_path="data/UET_DOC/doc.md",
            content_hash="hash",
        ),
        chunks=(),
    )
    llm = FakeLLM({"document": {"document_type": "quy_dinh", "confidence": 0.9}})

    with pytest.raises(ValueError, match="evidence_text"):
        await enrich_metadata(kg, llm)

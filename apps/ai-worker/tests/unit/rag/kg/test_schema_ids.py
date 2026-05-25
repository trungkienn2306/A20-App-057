from __future__ import annotations

import pytest

from src.rag.kg.ids import make_chunk_id, make_doc_id, make_entity_id, normalize_key
from src.rag.kg.schema import Chunk, EvidenceSpan, SourceDocument


def test_document_id_is_stable_for_equivalent_paths() -> None:
    first = make_doc_id("apps/ai-worker/data/UET_DOC/Quy Định.md")
    second = make_doc_id("apps\\ai-worker\\data\\UET_DOC\\Quy Định.md")

    assert first == second
    assert first.startswith("doc_")


def test_chunk_id_changes_when_content_changes() -> None:
    first = make_chunk_id("doc_abc", "Điều 1", 1, 1, "nội dung a")
    second = make_chunk_id("doc_abc", "Điều 1", 1, 1, "nội dung b")

    assert first != second
    assert first.startswith("chunk_")


def test_entity_id_normalizes_vietnamese_accents() -> None:
    assert make_entity_id("Đại học Công nghệ", "organization") == make_entity_id(
        "dai hoc cong nghe", "organization"
    )


def test_normalize_key_removes_noise() -> None:
    assert normalize_key("  ĐHQG-Hà Nội!!!  ") == "dhqg ha noi"


def test_schema_requires_confidence_range() -> None:
    with pytest.raises(ValueError):
        EvidenceSpan(text="evidence", page_start=1, page_end=1, confidence=1.5)


def test_chunk_embedding_text_defaults_to_content() -> None:
    document = SourceDocument(
        doc_id="doc_1",
        document_name="doc.md",
        source_path="data/doc.md",
        content_hash="abc",
    )
    chunk = Chunk(
        chunk_id="chunk_1",
        doc_id=document.doc_id,
        content="Nội dung",
        legal_path="Điều 1",
        page_start=1,
        page_end=1,
        chunk_hash="hash",
    )

    assert chunk.embedding_text == "Điều 1\nNội dung"


def test_chunk_embedding_vector_is_immutable_tuple() -> None:
    chunk = Chunk(
        chunk_id="chunk_1",
        doc_id="doc_1",
        content="Nội dung",
        legal_path="Điều 1",
        page_start=1,
        page_end=1,
        chunk_hash="hash",
        embedding=[0.1, 0.2],
    )

    assert chunk.embedding == (0.1, 0.2)

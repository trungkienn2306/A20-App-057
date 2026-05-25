from __future__ import annotations

from src.rag.kg.relation_types import SEMANTIC_RELATION_TYPES
from src.rag.kg.schema import CanonicalKG, Chunk, SourceDocument
from src.rag.llm.prompts import extraction_prompt


def test_extraction_prompt_uses_shared_relation_type_whitelist() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(),
    )

    prompt = extraction_prompt(kg)

    assert ", ".join(SEMANTIC_RELATION_TYPES) in prompt


def test_extraction_prompt_includes_all_provided_chunks() -> None:
    chunks = tuple(
        Chunk(
            chunk_id=f"chunk_{index}",
            doc_id="doc_1",
            content=f"Nội dung {index}",
            legal_path=f"Điều {index}",
            page_start=1,
            page_end=1,
            chunk_hash=f"hash_{index}",
        )
        for index in range(1, 14)
    )
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=chunks,
    )

    prompt = extraction_prompt(kg)

    assert "chunk_id=chunk_1" in prompt
    assert "chunk_id=chunk_13" in prompt


def test_extraction_prompt_marks_empty_chunk_batch() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Nội dung 1",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="hash_1",
            ),
        ),
    )

    prompt = extraction_prompt(kg, chunks=())

    assert "- (no chunks)" in prompt
    assert "chunk_id=chunk_1" not in prompt

from __future__ import annotations

from src.rag.ingestion.chunker import build_canonical_kg_from_markdown


def test_markdown_to_canonical_kg_smoke() -> None:
    markdown = """
{0}------------------------------------------------
Chương I QUY ĐỊNH CHUNG

Điều 1. Phạm vi

1. Sinh viên được xét khen thưởng theo quy định.
"""

    kg = build_canonical_kg_from_markdown(markdown, "doc.md", "data/doc.md")

    chunk = kg.chunks[0]

    assert kg.document.doc_id.startswith("doc_")
    assert kg.document.document_name == "doc.md"
    assert len(kg.chunks) == 1
    assert chunk.content == "Điều 1. Phạm vi\n\n1. Sinh viên được xét khen thưởng theo quy định."
    assert chunk.legal_path == "Chương I QUY ĐỊNH CHUNG > Điều 1. Phạm vi"
    assert chunk.page_start == 1
    assert chunk.page_end == 1

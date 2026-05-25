from __future__ import annotations

import pytest

from src.rag.ingestion.chunker import hybrid_chunk_markdown_preserve_tables, load_markdown


SAMPLE_MARKDOWN = """
{0}------------------------------------------------
# QUY ĐỊNH

Chương I QUY ĐỊNH CHUNG

Điều 1. Phạm vi áp dụng

1. Quy định này áp dụng cho sinh viên.

a) Sinh viên đủ điều kiện được khen thưởng.

{1}------------------------------------------------
| TT | Nội dung | Mức |
| --- | --- | --- |
| 1 | Khen thưởng cấp trường | Giấy khen |
{2}------------------------------------------------
| TT | Nội dung | Mức |
| --- | --- | --- |
| 2 | Khen thưởng cấp khoa | Giấy chứng nhận |

Điều 2. Trách nhiệm

1. Phòng công tác sinh viên chịu trách nhiệm hướng dẫn.
"""


def test_load_markdown_rejects_oversized_file(tmp_path) -> None:
    markdown_file = tmp_path / "large.md"
    markdown_file.write_text("abcdef", encoding="utf-8")

    with pytest.raises(ValueError, match="too large"):
        load_markdown(markdown_file, max_bytes=5)


def test_hybrid_chunker_keeps_split_table_as_one_chunk() -> None:
    chunks = hybrid_chunk_markdown_preserve_tables(
        SAMPLE_MARKDOWN,
        document_name="quy-dinh.md",
        source_path="data/quy-dinh.md",
    )

    table_chunks = [chunk for chunk in chunks if chunk.is_table]

    assert len(table_chunks) == 1
    assert "Khen thưởng cấp trường" in table_chunks[0].content
    assert "Khen thưởng cấp khoa" in table_chunks[0].content
    assert table_chunks[0].page_start == 2
    assert table_chunks[0].page_end == 3
    assert table_chunks[0].metadata["merged_from_fragments"] == 2


def test_hybrid_chunker_adds_page_metadata_to_text_chunks() -> None:
    chunks = hybrid_chunk_markdown_preserve_tables(
        SAMPLE_MARKDOWN,
        document_name="quy-dinh.md",
        source_path="data/quy-dinh.md",
    )

    text_chunk = next(chunk for chunk in chunks if "Quy định này áp dụng" in chunk.content)

    assert text_chunk.page_start == 1
    assert text_chunk.page_end == 1
    assert text_chunk.metadata["pages"] == [1]
    assert text_chunk.metadata["page_start"] == 1
    assert text_chunk.metadata["page_end"] == 1


def test_hybrid_chunker_keeps_bold_articles_and_lowercase_chapter_references() -> None:
    markdown = """
{0}------------------------------------------------
**Điều 1.** Sửa đổi Điều 3, chương II của quy định khen thưởng.

{1}------------------------------------------------
### **Điều 3, chương II: Quy định về xét “Thủ khoa ngành học”**
Nội dung xét thủ khoa ngành học.
"""

    chunks = hybrid_chunk_markdown_preserve_tables(
        markdown,
        document_name="quy-dinh.md",
        source_path="data/quy-dinh.md",
    )

    assert not any(chunk.legal_path.startswith("Chương II của") for chunk in chunks)
    assert any(
        chunk.page_start == 2
        and chunk.page_end == 2
        and chunk.legal_path.endswith("Điều 3, chương II: Quy định về xét “Thủ khoa ngành học”")
        for chunk in chunks
    )


def test_hybrid_chunker_adds_required_metadata_and_legal_path() -> None:
    chunks = hybrid_chunk_markdown_preserve_tables(
        SAMPLE_MARKDOWN,
        document_name="quy-dinh.md",
        source_path="data/quy-dinh.md",
    )

    assert chunks
    assert all(chunk.doc_id for chunk in chunks)
    assert all(chunk.metadata["document_name"] == "quy-dinh.md" for chunk in chunks)
    assert all(chunk.metadata["source_path"] == "data/quy-dinh.md" for chunk in chunks)
    assert any(chunk.legal_path == "Chương I QUY ĐỊNH CHUNG > Điều 1. Phạm vi áp dụng" for chunk in chunks)


def test_hybrid_chunker_is_deterministic() -> None:
    first = hybrid_chunk_markdown_preserve_tables(SAMPLE_MARKDOWN, "quy-dinh.md", "data/quy-dinh.md")
    second = hybrid_chunk_markdown_preserve_tables(SAMPLE_MARKDOWN, "quy-dinh.md", "data/quy-dinh.md")

    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
    assert [chunk.content for chunk in first] == [chunk.content for chunk in second]

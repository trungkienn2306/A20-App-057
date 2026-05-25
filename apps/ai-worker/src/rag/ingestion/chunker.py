from __future__ import annotations

from pathlib import Path
from typing import Any

from src.rag.ingestion.hierarchy_parser import (
    split_by_clauses,
    split_by_points,
    split_into_articles,
    split_into_chapters,
)
from src.rag.ingestion.markdown_normalizer import (
    PAGE_MARKER_RE,
    clean_heading_title,
    extract_page_markers,
    normalize_text,
    pages_for_span,
    remove_page_markers_from_text,
)
from src.rag.ingestion.table_parser import protect_markdown_tables, split_text_by_table_tokens
from src.rag.kg.ids import content_hash, make_chunk_id, make_doc_id
from src.rag.kg.schema import CanonicalKG, Chunk, SourceDocument


def load_markdown(file_path: str | Path, max_bytes: int = 10_000_000) -> str:
    path = Path(file_path)
    if path.suffix.lower() != ".md":
        raise ValueError(f"Only .md files can be ingested: {path.name}")
    if path.stat().st_size > max_bytes:
        raise ValueError(f"Markdown file is too large: {path}")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 markdown file: {path}") from exc


def token_len_rough(text: str) -> int:
    return max(1, len(text) // 4)


def hybrid_chunk_markdown_preserve_tables(
    markdown_text: str,
    document_name: str,
    source_path: str,
    decision_no: str | None = None,
    issued_date: str | None = None,
    max_article_tokens: int = 1000,
    max_clause_tokens: int = 900,
) -> tuple[Chunk, ...]:
    text = normalize_text(markdown_text)
    page_markers = extract_page_markers(text)
    protected_text, table_map = protect_markdown_tables(text, page_markers)
    doc_id = make_doc_id(source_path)
    chunks: list[Chunk] = []

    chapter_cursor = 0
    for chapter in split_into_chapters(protected_text):
        chapter_start, chapter_end = _find_text_span(
            protected_text,
            chapter["text"],
            chapter_cursor,
            len(protected_text),
            chapter["start"],
            chapter["end"],
        )
        chapter_cursor = chapter_end
        article_cursor = chapter_start
        chapter_title = clean_heading_title(chapter["title"])
        for article in split_into_articles(chapter["text"]):
            article_start, article_end = _find_text_span(
                protected_text,
                article["text"],
                article_cursor,
                chapter_end,
                chapter_start + article["start"],
                chapter_start + article["end"],
            )
            article_cursor = article_end
            article_title = clean_heading_title(article["title"])
            article_id = f"{chapter_title} > {article_title}"
            base_metadata = {
                "document_name": document_name,
                "source_path": source_path,
                "decision_no": decision_no,
                "issued_date": issued_date,
                "chapter": chapter_title,
                "article": article_title,
                **_page_metadata(pages_for_span(page_markers, article_start, article_end)),
            }
            chunks.extend(
                _chunks_from_article_parts(
                    article_text=article["text"],
                    article_start=article_start,
                    article_id=article_id,
                    doc_id=doc_id,
                    page_markers=page_markers,
                    table_map=table_map,
                    base_metadata=base_metadata,
                    max_article_tokens=max_article_tokens,
                    max_clause_tokens=max_clause_tokens,
                    order_offset=len(chunks),
                )
            )
    return tuple(chunks)


def _find_text_span(
    source: str,
    section_text: str,
    search_start: int,
    search_end: int,
    fallback_start: int,
    fallback_end: int,
) -> tuple[int, int]:
    found = source.find(section_text, search_start, search_end)
    if found == -1:
        found = source.find(section_text, search_start)
    if found == -1:
        return fallback_start, fallback_end
    return found, found + len(section_text)


def _trim_page_marker_edges(text: str, start: int, end: int) -> tuple[int, int]:
    segment = text[start:end]
    while True:
        stripped = segment.lstrip()
        leading_spaces = len(segment) - len(stripped)
        match = PAGE_MARKER_RE.match(stripped)
        if match is None:
            break
        start += leading_spaces + match.end()
        segment = text[start:end]

    while True:
        stripped = segment.rstrip()
        trailing_spaces = len(segment) - len(stripped)
        matches = list(PAGE_MARKER_RE.finditer(stripped))
        if not matches or matches[-1].end() != len(stripped):
            break
        end -= trailing_spaces + len(stripped) - matches[-1].start()
        segment = text[start:end]

    return start, end


def _page_metadata(pages: list[int]) -> dict[str, Any]:
    if not pages:
        return {"pages": [], "page_start": None, "page_end": None}
    return {"pages": pages, "page_start": min(pages), "page_end": max(pages)}


def build_canonical_kg_from_markdown(
    markdown_text: str,
    document_name: str,
    source_path: str,
) -> CanonicalKG:
    chunks = hybrid_chunk_markdown_preserve_tables(markdown_text, document_name, source_path)
    document = SourceDocument(
        doc_id=make_doc_id(source_path),
        document_name=document_name,
        source_path=source_path,
        content_hash=content_hash(markdown_text),
    )
    return CanonicalKG(document=document, chunks=chunks)


def _chunks_from_article_parts(
    article_text: str,
    article_start: int,
    article_id: str,
    doc_id: str,
    page_markers: list[dict[str, Any]],
    table_map: dict[str, dict],
    base_metadata: dict,
    max_article_tokens: int,
    max_clause_tokens: int,
    order_offset: int,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    text_part_counter = 0
    table_counter = 0
    part_cursor = 0

    for part in split_text_by_table_tokens(article_text):
        order = order_offset + len(chunks) + 1
        part_start, part_end = _find_text_span(
            article_text,
            part["content"],
            part_cursor,
            len(article_text),
            part_cursor,
            part_cursor + len(part["content"]),
        )
        part_cursor = part_end
        if part["type"] == "table_token":
            table_counter += 1
            table = table_map.get(part["content"])
            if table:
                chunks.append(_make_table_chunk(doc_id, article_id, table, base_metadata, order))
            continue

        text_part_counter += 1
        content_start, content_end = _trim_page_marker_edges(article_text, part_start, part_end)
        span_start, span_end = (content_start, content_end) if content_start < content_end else (part_start, part_end)
        part_pages = pages_for_span(page_markers, article_start + span_start, article_start + span_end)
        chunks.extend(
            _chunk_text_piece_hierarchical(
                part["content"],
                doc_id,
                article_id,
                {**base_metadata, **_page_metadata(part_pages), "text_part": text_part_counter},
                max_article_tokens,
                max_clause_tokens,
                order,
            )
        )
    return chunks


def _make_table_chunk(
    doc_id: str,
    legal_path: str,
    table: dict,
    base_metadata: dict,
    order: int,
) -> Chunk:
    content = table["content"].strip()
    metadata = {
        **base_metadata,
        "level": "table",
        "legal_path": legal_path,
        "is_table": True,
        "table_id": table["table_id"],
        "table_kind": table["kind"],
        "merged_from_fragments": table.get("merged_from_fragments", 1),
        "n_cols": table.get("n_cols"),
        "pages": table.get("pages", []),
        "page_start": table.get("page_start"),
        "page_end": table.get("page_end"),
        "chunking_strategy": "markdown_table_preserved_as_single_chunk",
    }
    return Chunk(
        chunk_id=make_chunk_id(doc_id, legal_path, table.get("page_start"), order, content),
        doc_id=doc_id,
        content=content,
        legal_path=legal_path,
        page_start=table.get("page_start"),
        page_end=table.get("page_end"),
        chunk_hash=content_hash(content),
        level="table",
        is_table=True,
        metadata=metadata,
    )


def _chunk_text_piece_hierarchical(
    text: str,
    doc_id: str,
    legal_path: str,
    base_metadata: dict,
    max_article_tokens: int,
    max_clause_tokens: int,
    order: int,
) -> list[Chunk]:
    text = remove_page_markers_from_text(text).strip()
    if not text:
        return []
    if token_len_rough(text) <= max_article_tokens:
        return [_make_text_chunk(doc_id, legal_path, text, base_metadata, "article_or_article_part", order)]

    clauses = split_by_clauses(text)
    if not clauses:
        return _split_long_text(doc_id, legal_path, text, base_metadata, max_article_tokens, order)

    chunks: list[Chunk] = []
    for clause_index, clause in enumerate(clauses, start=1):
        clause_path = f"{legal_path} > {clause['title']}"
        clause_text = clause["text"].strip()
        if token_len_rough(clause_text) <= max_clause_tokens:
            chunks.append(_make_text_chunk(doc_id, clause_path, clause_text, base_metadata, "clause", order + clause_index))
            continue
        points = split_by_points(clause_text)
        if not points:
            chunks.extend(_split_long_text(doc_id, clause_path, clause_text, base_metadata, max_clause_tokens, order + clause_index))
            continue
        for point_index, point in enumerate(points, start=1):
            point_path = f"{clause_path} > {point['title']}"
            chunks.append(_make_text_chunk(doc_id, point_path, point["text"], base_metadata, "point", order + clause_index + point_index))
    return chunks


def _make_text_chunk(
    doc_id: str,
    legal_path: str,
    text: str,
    base_metadata: dict,
    level: str,
    order: int,
) -> Chunk:
    page_start = base_metadata.get("page_start")
    page_end = base_metadata.get("page_end")
    metadata = {
        **base_metadata,
        "level": level,
        "legal_path": legal_path,
        "is_table": False,
        "chunking_strategy": "hybrid_hierarchical_text",
    }
    return Chunk(
        chunk_id=make_chunk_id(doc_id, legal_path, page_start, order, text),
        doc_id=doc_id,
        content=text,
        legal_path=legal_path,
        page_start=page_start,
        page_end=page_end,
        chunk_hash=content_hash(text),
        level=level,
        is_table=False,
        text_part=base_metadata.get("text_part"),
        metadata=metadata,
    )


def _split_long_text(
    doc_id: str,
    legal_path: str,
    text: str,
    base_metadata: dict,
    max_tokens: int,
    order: int,
) -> list[Chunk]:
    max_chars = max_tokens * 4
    parts = [text[index : index + max_chars].strip() for index in range(0, len(text), max_chars)]
    return [
        _make_text_chunk(
            doc_id,
            f"{legal_path} > Phần {index}",
            part,
            {**base_metadata, "part": index, "split_reason": "fallback_sentence_splitter"},
            "article_fallback",
            order + index,
        )
        for index, part in enumerate(parts, start=1)
        if part
    ]

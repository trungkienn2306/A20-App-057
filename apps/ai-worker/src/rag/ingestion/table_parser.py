from __future__ import annotations

import re
from typing import Any

from src.rag.ingestion.markdown_normalizer import (
    PAGE_MARKER_RE,
    extract_page_markers,
    pages_for_span,
)


TABLE_TOKEN_FMT = "[[TABLE_BLOCK_{i}]]"


def is_page_marker_line(line: str) -> bool:
    return PAGE_MARKER_RE.fullmatch(line.strip()) is not None


def is_markdown_table_separator(line: str) -> bool:
    stripped = line.strip()
    if "|" not in stripped:
        return False
    cells = [cell.strip() for cell in stripped.strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells)


def split_md_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_blank_or_page_noise(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    no_pages = PAGE_MARKER_RE.sub("", stripped).strip()
    if not no_pages:
        return True
    return bool(re.fullmatch(r"\d{1,4}|[-_=]{5,}|!\[[^\]]*\]\([^)]+\)", no_pages))


def find_markdown_table_spans(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines(keepends=True)
    offsets: list[int] = []
    cursor = 0
    for line in lines:
        offsets.append(cursor)
        cursor += len(line)

    spans: list[dict[str, Any]] = []
    index = 0
    while index < len(lines) - 1:
        if "|" in lines[index] and is_markdown_table_separator(lines[index + 1]):
            start_index = index
            end_index = index + 2
            while end_index < len(lines):
                candidate = lines[end_index].strip()
                if candidate and "|" in candidate:
                    end_index += 1
                    continue
                if is_page_marker_line(candidate):
                    break
                break

            table_lines = [
                line.rstrip("\n")
                for line in lines[start_index:end_index]
                if not is_page_marker_line(line.strip())
            ]
            spans.append(
                {
                    "start": offsets[start_index],
                    "end": offsets[end_index] if end_index < len(lines) else len(text),
                    "lines": table_lines,
                    "n_cols": len(split_md_row(table_lines[0])) if table_lines else 0,
                }
            )
            index = end_index
            continue
        index += 1
    return spans


def looks_like_continuation_table(prev: dict[str, Any], curr: dict[str, Any], between_text: str) -> bool:
    if prev["n_cols"] == 0 or prev["n_cols"] != curr["n_cols"]:
        return False
    if is_blank_or_page_noise(between_text):
        return True
    between_no_pages = PAGE_MARKER_RE.sub("", between_text).strip()
    return len(between_no_pages) <= 120 and not re.search(r"(?im)^\s*(Chương|Điều)\s+", between_no_pages)


def merge_markdown_table_lines(table_group: list[dict[str, Any]]) -> str:
    merged_lines: list[str] = []
    for index, table in enumerate(table_group):
        lines = [line for line in table["lines"] if line.strip()]
        if index == 0:
            merged_lines.extend(lines)
            continue
        continuation_rows = lines[2:] if len(lines) >= 2 and is_markdown_table_separator(lines[1]) else lines
        while continuation_rows and all(cell == "" for cell in split_md_row(continuation_rows[0])):
            continuation_rows = continuation_rows[1:]
        merged_lines.extend(continuation_rows)
    return "\n".join(line.rstrip() for line in merged_lines if line.strip()).strip()


def merge_table_spans(text: str, spans: list[dict[str, Any]], page_markers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not spans:
        return []

    merged: list[dict[str, Any]] = []
    current_group = [spans[0]]
    for current in spans[1:]:
        previous = current_group[-1]
        if looks_like_continuation_table(previous, current, text[previous["end"] : current["start"]]):
            current_group.append(current)
            continue
        merged.append(_build_merged_span(text, current_group, page_markers))
        current_group = [current]
    merged.append(_build_merged_span(text, current_group, page_markers))
    return merged


def _build_merged_span(text: str, table_group: list[dict[str, Any]], page_markers: list[dict[str, Any]]) -> dict[str, Any]:
    start = table_group[0]["start"]
    end = table_group[-1]["end"]
    pages = pages_for_span(page_markers, start, end)
    return {
        "start": start,
        "end": end,
        "tables": tuple(table_group),
        "content": merge_markdown_table_lines(table_group),
        "pages": tuple(pages),
    }


def protect_markdown_tables(text: str, page_markers: list[dict[str, Any]] | None = None) -> tuple[str, dict[str, dict[str, Any]]]:
    markers = page_markers if page_markers is not None else extract_page_markers(text)
    spans = merge_table_spans(text, find_markdown_table_spans(text), markers)
    if not spans:
        return text, {}

    output: list[str] = []
    table_map: dict[str, dict[str, Any]] = {}
    cursor = 0
    for index, span in enumerate(spans, start=1):
        output.append(text[cursor : span["start"]])
        token = TABLE_TOKEN_FMT.format(i=index)
        pages = list(span["pages"])
        table_map[token] = {
            "table_id": f"table_{index}",
            "kind": "markdown",
            "content": span["content"],
            "merged_from_fragments": len(span["tables"]),
            "n_cols": span["tables"][0].get("n_cols"),
            "pages": pages,
            "page_start": min(pages) if pages else None,
            "page_end": max(pages) if pages else None,
        }
        output.append(f"\n{token}\n")
        cursor = span["end"]
    output.append(text[cursor:])
    return "".join(output), table_map


def split_text_by_table_tokens(text: str) -> list[dict[str, str]]:
    parts: list[dict[str, str]] = []
    cursor = 0
    token_re = re.compile(r"\[\[TABLE_BLOCK_\d+\]\]")
    for match in token_re.finditer(text):
        before = text[cursor : match.start()].strip()
        if before:
            parts.append({"type": "text", "content": before})
        parts.append({"type": "table_token", "content": match.group(0)})
        cursor = match.end()
    after = text[cursor:].strip()
    if after:
        parts.append({"type": "text", "content": after})
    return parts

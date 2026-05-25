from __future__ import annotations

import html
import re
from typing import Any


PAGE_MARKER_RE = re.compile(r"(?m)^\s*\{(\d+)\}\s*-{5,}\s*$")


def normalize_text(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = html.unescape(normalized)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = PAGE_MARKER_RE.sub(lambda m: f"{{{m.group(1)}}}------------------------------------------------", normalized)
    normalized = re.sub(r"\n{5,}", "\n\n\n", normalized)
    return normalized.strip()


def extract_page_markers(text: str) -> list[dict[str, Any]]:
    return [
        {
            "page_index": int(match.group(1)),
            "page_number": int(match.group(1)) + 1,
            "start": match.start(),
            "end": match.end(),
            "raw": match.group(0),
        }
        for match in PAGE_MARKER_RE.finditer(text)
    ]


def pages_for_span(page_markers: list[dict[str, Any]], start: int, end: int) -> list[int]:
    if not page_markers:
        return []

    pages: list[int] = []
    for index, marker in enumerate(page_markers):
        page_start = marker["end"]
        page_end = page_markers[index + 1]["start"] if index + 1 < len(page_markers) else 10**18
        if page_start < end and page_end > start:
            pages.append(marker["page_number"])

    if start < page_markers[0]["start"]:
        pages.insert(0, 1)

    return list(dict.fromkeys(pages))


def remove_page_markers_from_text(text: str) -> str:
    return PAGE_MARKER_RE.sub("", text).strip()


def clean_heading_title(title: str) -> str:
    cleaned = re.sub(r"\*+", "", title)
    return re.sub(r"\s+", " ", cleaned).strip()

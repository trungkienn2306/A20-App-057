from __future__ import annotations

import re
from typing import Any

from src.rag.ingestion.markdown_normalizer import clean_heading_title


CHAPTER_RE = re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*{1,3})?(Chương\s+(?:[IVXLCDM]+|\d+)\b(?:\s*[:\.\-]?\s*.*?))(?:\*{1,3})?\s*$")
ARTICLE_RE = re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*{1,3})?(Điều\s+\d+\s*[\.:]?\s*.*?)(?:\*{1,3})?\s*$")
CLAUSE_RE = re.compile(r"(?m)^\s*(\d+)\.\s+")
POINT_RE = re.compile(r"(?m)^\s*([a-zA-ZđĐ])\)\s+")


def split_by_regex_positions(text: str, pattern: re.Pattern[str]) -> list[dict[str, Any]]:
    matches = list(pattern.finditer(text))
    sections: list[dict[str, Any]] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections.append(
            {
                "title": clean_heading_title(match.group(1).strip()),
                "text": text[start:end].strip(),
                "start": start,
                "end": end,
            }
        )
    return sections


def split_into_chapters(text: str) -> list[dict[str, Any]]:
    chapters = split_by_regex_positions(text, CHAPTER_RE)
    if not chapters:
        return [{"title": "Không xác định chương", "text": text, "start": 0, "end": len(text)}]
    first_start = chapters[0]["start"]
    if first_start > 0 and text[:first_start].strip():
        chapters.insert(0, {"title": "Phần mở đầu", "text": text[:first_start].strip(), "start": 0, "end": first_start})
    return chapters


def split_into_articles(chapter_text: str) -> list[dict[str, Any]]:
    articles = split_by_regex_positions(chapter_text, ARTICLE_RE)
    if not articles:
        return [{"title": "Không xác định điều", "text": chapter_text, "start": 0, "end": len(chapter_text)}]
    return articles


def split_by_clauses(article_text: str) -> list[dict[str, Any]]:
    matches = list(CLAUSE_RE.finditer(article_text))
    if not matches:
        return []
    intro = article_text[: matches[0].start()].strip()
    clauses: list[dict[str, Any]] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(article_text)
        text = article_text[start:end].strip()
        clauses.append({"title": f"Khoản {match.group(1)}", "text": f"{intro}\n\n{text}".strip() if intro else text})
    return clauses


def split_by_points(clause_text: str) -> list[dict[str, Any]]:
    matches = list(POINT_RE.finditer(clause_text))
    if not matches:
        return []
    intro = clause_text[: matches[0].start()].strip()
    points: list[dict[str, Any]] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(clause_text)
        text = clause_text[start:end].strip()
        points.append({"title": f"Điểm {match.group(1)})", "text": f"{intro}\n\n{text}".strip() if intro else text})
    return points

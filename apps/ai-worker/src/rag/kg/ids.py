from __future__ import annotations

import hashlib
import re
import unicodedata


def normalize_key(value: str) -> str:
    prepared = value.replace("\\", "/").replace("Đ", "D").replace("đ", "d")
    normalized = unicodedata.normalize("NFKD", prepared)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9/.]+", " ", ascii_text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def stable_hash(*parts: str, length: int = 16) -> str:
    raw = "||".join(normalize_key(part) for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:length]


def content_hash(content: str, length: int = 16) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:length]


def make_doc_id(source_path: str) -> str:
    return f"doc_{stable_hash(source_path)}"


def make_chunk_id(
    doc_id: str,
    legal_path: str,
    page_start: int | None,
    order: int,
    content: str,
) -> str:
    page = "" if page_start is None else str(page_start)
    return f"chunk_{stable_hash(doc_id, legal_path, page, str(order), content_hash(content))}"


def make_entity_id(name: str, entity_type: str) -> str:
    return f"entity_{stable_hash(entity_type, name)}"

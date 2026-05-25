from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


Metadata = dict[str, Any]


@dataclass(frozen=True, slots=True)
class EvidenceSpan:
    text: str
    page_start: int | None
    page_end: int | None
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class SourceDocument:
    doc_id: str
    document_name: str
    source_path: str
    content_hash: str
    document_type: str | None = None
    issuer: str | None = None
    issued_date: str | None = None
    effective_date: str | None = None
    metadata: Metadata = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Chunk:
    chunk_id: str
    doc_id: str
    content: str
    legal_path: str
    page_start: int | None
    page_end: int | None
    chunk_hash: str
    level: str = "article"
    is_table: bool = False
    embedding_text: str | None = None
    embedding: tuple[float, ...] = ()
    text_part: int | None = None
    clause_no: str | None = None
    point_label: str | None = None
    keywords: tuple[str, ...] = ()
    metadata: Metadata = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.embedding_text is None:
            object.__setattr__(self, "embedding_text", f"{self.legal_path}\n{self.content}".strip())
        object.__setattr__(self, "embedding", tuple(float(value) for value in self.embedding))
        object.__setattr__(self, "keywords", tuple(self.keywords))


@dataclass(frozen=True, slots=True)
class Entity:
    entity_id: str
    name: str
    normalized_name: str
    entity_type: str
    aliases: tuple[str, ...] = ()
    description: str = ""
    confidence: float = 1.0
    source_chunk_ids: tuple[str, ...] = ()
    metadata: Metadata = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        object.__setattr__(self, "aliases", tuple(self.aliases))
        object.__setattr__(self, "source_chunk_ids", tuple(self.source_chunk_ids))


@dataclass(frozen=True, slots=True)
class Relation:
    source_entity_id: str
    target_entity_id: str
    relation_type: str
    description: str
    source_chunk_ids: tuple[str, ...]
    keywords: tuple[str, ...] = ()
    weight: float = 1.0
    evidence_text: str = ""
    confidence: float = 1.0
    metadata: Metadata = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        object.__setattr__(self, "source_chunk_ids", tuple(self.source_chunk_ids))
        object.__setattr__(self, "keywords", tuple(self.keywords))


@dataclass(frozen=True, slots=True)
class CanonicalKG:
    document: SourceDocument
    chunks: tuple[Chunk, ...]
    entities: tuple[Entity, ...] = ()
    relations: tuple[Relation, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "chunks", tuple(self.chunks))
        object.__setattr__(self, "entities", tuple(self.entities))
        object.__setattr__(self, "relations", tuple(self.relations))

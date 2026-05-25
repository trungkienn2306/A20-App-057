from __future__ import annotations

from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class RetrievalQuery:
    query: str
    session_id: str | None = None
    top_k: int | None = None
    user_id: str | None = None
    role: str | None = None


@dataclass(frozen=True, slots=True)
class Citation:
    chunk_id: str
    document_name: str = ""
    legal_path: str = ""
    page_start: int | None = None
    page_end: int | None = None


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: str
    content: str
    score: float
    source: str
    document_name: str = ""
    legal_path: str = ""
    page_start: int | None = None
    page_end: int | None = None
    embedding_text: str = ""
    summary: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def with_score(self, score: float, source: str | None = None) -> RetrievedChunk:
        return replace(self, score=float(score), source=source or self.source)

    def to_citation(self) -> Citation:
        return Citation(
            chunk_id=self.chunk_id,
            document_name=self.document_name,
            legal_path=self.legal_path,
            page_start=self.page_start,
            page_end=self.page_end,
        )


@dataclass(frozen=True, slots=True)
class GraphEvidence:
    evidence_id: str
    subject: str
    predicate: str
    object: str
    score: float
    relation_type: str
    description: str = ""
    evidence_text: str = ""
    source_entity_ids: tuple[str, ...] = ()
    source_chunk_ids: tuple[str, ...] = ()
    confidence: float = 1.0
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


@dataclass(frozen=True, slots=True)
class GraphPathEvidence:
    path_id: str
    nodes: tuple[str, ...]
    relationships: tuple[str, ...]
    score: float
    source_chunk_ids: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


@dataclass(frozen=True, slots=True)
class PackedContext:
    text: str
    citations: list[Citation]
    graph_evidence: tuple[GraphEvidence, ...] = ()


@dataclass(frozen=True, slots=True)
class RerankResult:
    chunks: list[RetrievedChunk]
    status: str
    error_type: str | None = None


@dataclass(frozen=True, slots=True)
class GeneratedAnswer:
    answer: str
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    usage_source: str = "unknown"


@dataclass(frozen=True, slots=True)
class RagAnswerResult:
    answer: str
    citations: list[Citation]
    metadata: dict[str, Any] = field(default_factory=dict)

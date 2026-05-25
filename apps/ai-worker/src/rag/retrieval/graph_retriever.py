from __future__ import annotations

from typing import Any, Protocol

from src.rag.retrieval.models import GraphEvidence


class SupportsGraphStore(Protocol):
    async def match_entities(self, query: str, top_k: int) -> list[str]: ...

    async def semantic_match_entities(self, embedding: list[float], top_k: int) -> list[str]: ...

    async def relation_search(
        self,
        entity_ids: list[str],
        top_k: int,
    ) -> list[dict[str, Any]]: ...


class GraphRetriever:
    def __init__(self, *, store: SupportsGraphStore, top_k: int, entity_top_k: int | None = None) -> None:
        self._store = store
        self._top_k = top_k
        self._entity_top_k = top_k if entity_top_k is None else entity_top_k

    async def retrieve(self, query: str, embedding: list[float] | None = None) -> list[GraphEvidence]:
        query_text = query.strip()
        if not query_text or self._top_k <= 0 or self._entity_top_k <= 0:
            return []
        semantic_entity_ids = (
            await self._store.semantic_match_entities(embedding, self._entity_top_k)
            if embedding
            else []
        )
        lexical_entity_ids = await self._store.match_entities(query_text, self._entity_top_k)
        entity_ids = _dedupe_entity_ids([*semantic_entity_ids, *lexical_entity_ids])[
            : self._entity_top_k
        ]
        if not entity_ids:
            return []
        rows = await self._store.relation_search(entity_ids, self._top_k * 3)
        evidence = [_graph_evidence_from_row(row) for row in rows]
        deduped = _dedupe_graph_evidence(evidence)
        return sorted(deduped, key=lambda item: item.score, reverse=True)[: self._top_k]


def _dedupe_entity_ids(entity_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for entity_id in entity_ids:
        if entity_id in seen:
            continue
        seen.add(entity_id)
        deduped.append(entity_id)
    return deduped


def _graph_evidence_from_row(row: dict[str, Any]) -> GraphEvidence:
    source = row.get("source") or {}
    target = row.get("target") or {}
    relation = row.get("relation") or {}
    source_id = _string_value(source, "entity_id")
    target_id = _string_value(target, "entity_id")
    relation_type = _relation_type(row, relation)
    source_chunk_ids = tuple(str(chunk_id) for chunk_id in _list_value(relation, "source_chunk_ids") if chunk_id)
    confidence = float(_value(relation, "confidence", 1.0) or 1.0)
    weight = float(_value(relation, "weight", 1.0) or 1.0)
    return GraphEvidence(
        evidence_id=_evidence_id(source_id, relation_type, target_id, source_chunk_ids),
        subject=_string_value(source, "name") or source_id,
        predicate=relation_type,
        object=_string_value(target, "name") or target_id,
        score=round(confidence * weight, 6),
        relation_type=relation_type,
        description=str(_value(relation, "description", "") or ""),
        evidence_text=str(_value(relation, "evidence_text", "") or ""),
        source_entity_ids=tuple(entity_id for entity_id in (source_id, target_id) if entity_id),
        source_chunk_ids=source_chunk_ids,
        confidence=confidence,
    )


def _dedupe_graph_evidence(evidence: list[GraphEvidence]) -> list[GraphEvidence]:
    best_by_key: dict[tuple[str, str, str, tuple[str, ...]], GraphEvidence] = {}
    for item in evidence:
        key = (item.subject, item.predicate, item.object, item.source_chunk_ids)
        previous = best_by_key.get(key)
        if previous is None or item.score > previous.score:
            best_by_key[key] = item
    return list(best_by_key.values())


def _evidence_id(source_id: str, relation_type: str, target_id: str, source_chunk_ids: tuple[str, ...]) -> str:
    chunk_suffix = ",".join(source_chunk_ids)
    return f"{source_id}:{relation_type}:{target_id}:{chunk_suffix}" if chunk_suffix else f"{source_id}:{relation_type}:{target_id}"


def _relation_type(row: dict[str, Any], relation: Any) -> str:
    relation_type = str(row.get("relation_type") or _value(relation, "relation_type", "") or "")
    return relation_type or type(relation).__name__


def _list_value(container: Any, key: str) -> list[Any]:
    value = _value(container, key, [])
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _string_value(container: Any, key: str) -> str:
    return str(_value(container, key, "") or "")


def _value(container: Any, key: str, default: Any = None) -> Any:
    if hasattr(container, "get"):
        return container.get(key, default)
    return getattr(container, key, default)

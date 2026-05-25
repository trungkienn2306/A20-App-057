from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Protocol

from src.rag.kg.normalizer import entity_id_for, normalize_entity_name
from src.rag.kg.schema import CanonicalKG, Chunk, Entity, Relation
from src.rag.llm.client import parse_json_response
from src.rag.llm.prompts import extraction_prompt

class SupportsAInvoke(Protocol):
    async def ainvoke(self, prompt: str) -> object:
        ...


DEFAULT_EXTRACTION_BATCH_SIZE = 12
MAX_ENTITIES = 600
MAX_FALLBACK_ENTITIES = 50
MAX_RELATIONS = 500


async def extract_knowledge_graph(
    kg: CanonicalKG,
    llm: SupportsAInvoke,
    batch_size: int = DEFAULT_EXTRACTION_BATCH_SIZE,
) -> CanonicalKG:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")

    if not kg.chunks:
        return CanonicalKG(document=kg.document, chunks=kg.chunks)

    payload = {"entities": [], "relations": []}
    for chunks in _chunk_batches(kg.chunks, batch_size):
        response = await llm.ainvoke(extraction_prompt(kg, chunks=chunks))
        batch_payload = parse_json_response(response)
        payload["entities"].extend(_payload_list(batch_payload, "entities")[:MAX_ENTITIES])
        payload["relations"].extend(_payload_list(batch_payload, "relations")[:MAX_RELATIONS])

    valid_chunk_ids = {chunk.chunk_id for chunk in kg.chunks}
    entities = list(_build_entities(payload["entities"], valid_chunk_ids))
    entity_lookup = {(entity.normalized_name, entity.entity_type): entity for entity in entities}
    relations = _build_relations(payload["relations"], valid_chunk_ids, entities, entity_lookup)
    return CanonicalKG(
        document=kg.document,
        chunks=kg.chunks,
        entities=entities,
        relations=relations,
    )


def _chunk_batches(chunks: tuple[Chunk, ...], batch_size: int) -> Iterator[tuple[Chunk, ...]]:
    for index in range(0, len(chunks), batch_size):
        yield chunks[index : index + batch_size]


def _payload_list(payload: dict[str, Any], key: str) -> list[Any]:
    items = payload.get(key, [])
    if not isinstance(items, list):
        raise ValueError(f"{key} must be a list")
    return items


def _build_entities(items: Any, valid_chunk_ids: set[str]) -> tuple[Entity, ...]:
    if not isinstance(items, list):
        raise ValueError("entities must be a list")
    entities_by_id: dict[str, Entity] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        entity_type = str(item.get("entity_type") or "other").strip()
        if not name:
            continue
        normalized_name = normalize_entity_name(name)
        entity_id = entity_id_for(name, entity_type)
        confidence = float(item.get("confidence", 0))
        if not 0 <= confidence <= 1:
            raise ValueError(f"Invalid confidence for entity {name}")
        entity = Entity(
            entity_id=entity_id,
            name=name,
            normalized_name=normalized_name,
            entity_type=entity_type,
            aliases=_require_string_list(item.get("aliases", []), "aliases"),
            description=str(item.get("description") or ""),
            confidence=confidence,
            source_chunk_ids=_valid_source_chunk_ids(
                _require_string_list(item.get("source_chunk_ids", []), "source_chunk_ids"),
                valid_chunk_ids,
            ),
        )
        existing = entities_by_id.get(entity_id)
        entities_by_id[entity_id] = _merge_entities(existing, entity) if existing else entity
    return tuple(entities_by_id.values())


def _merge_entities(existing: Entity, incoming: Entity) -> Entity:
    description = incoming.description if len(incoming.description) > len(existing.description) else existing.description
    return Entity(
        entity_id=existing.entity_id,
        name=existing.name,
        normalized_name=existing.normalized_name,
        entity_type=existing.entity_type,
        aliases=_unique_tuple(existing.aliases, incoming.aliases),
        description=description,
        confidence=max(existing.confidence, incoming.confidence),
        source_chunk_ids=_unique_tuple(existing.source_chunk_ids, incoming.source_chunk_ids),
    )


def _unique_tuple(first: tuple[str, ...], second: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*first, *second)))


def _build_relations(
    items: Any,
    valid_chunk_ids: set[str],
    entities: list[Entity],
    entity_lookup: dict[tuple[str, str], Entity],
) -> tuple[Relation, ...]:
    if not isinstance(items, list):
        raise ValueError("relations must be a list")
    relations: list[Relation] = []
    fallback_entities_created = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        if not item.get("evidence_text"):
            continue
        confidence = float(item.get("confidence", 0))
        if not 0 <= confidence <= 1:
            continue
        try:
            source_chunk_ids = _valid_source_chunk_ids(
                _require_string_list(item.get("source_chunk_ids", []), "source_chunk_ids"),
                valid_chunk_ids,
            )
            if valid_chunk_ids and not source_chunk_ids:
                continue
            fallback_slots = MAX_FALLBACK_ENTITIES - fallback_entities_created
            entity_count = len(entities)
            source = _relation_entity(item, "source", confidence, source_chunk_ids, entities, entity_lookup, fallback_slots)
            fallback_entities_created += len(entities) - entity_count
            fallback_slots = MAX_FALLBACK_ENTITIES - fallback_entities_created
            entity_count = len(entities)
            target = _relation_entity(item, "target", confidence, source_chunk_ids, entities, entity_lookup, fallback_slots)
            fallback_entities_created += len(entities) - entity_count
        except ValueError:
            continue
        relations.append(
            Relation(
                source_entity_id=source.entity_id,
                target_entity_id=target.entity_id,
                relation_type=str(item.get("relation_type") or "RELATES_TO"),
                description=str(item.get("description") or ""),
                source_chunk_ids=source_chunk_ids,
                evidence_text=str(item["evidence_text"]),
                confidence=confidence,
            )
        )
    return tuple(relations)


def _require_string_list(value: Any, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{label} must be a list of strings")
    return tuple(item for item in value if item)


def _valid_source_chunk_ids(source_chunk_ids: tuple[str, ...], valid_chunk_ids: set[str]) -> tuple[str, ...]:
    if not valid_chunk_ids:
        return ()
    return tuple(chunk_id for chunk_id in source_chunk_ids if chunk_id in valid_chunk_ids)


def _relation_entity(
    item: dict[str, Any],
    side: str,
    confidence: float,
    source_chunk_ids: tuple[str, ...],
    entities: list[Entity],
    entity_lookup: dict[tuple[str, str], Entity],
    fallback_slots: int,
) -> Entity:
    name_key = f"{side}_entity_name"
    type_key = f"{side}_entity_type"
    name = str(item.get(name_key) or "").strip()
    entity_type = str(item.get(type_key) or "").strip()
    if not name:
        raise ValueError(f"Missing {name_key} for relation")
    if not entity_type:
        raise ValueError(f"Missing {type_key} for relation")
    key = (normalize_entity_name(name), entity_type)
    entity = entity_lookup.get(key)
    if entity is not None:
        return entity
    if fallback_slots <= 0:
        raise ValueError("Too many fallback entities in relation endpoints")
    entity = Entity(
        entity_id=entity_id_for(name, entity_type),
        name=name,
        normalized_name=key[0],
        entity_type=entity_type,
        description=str(item.get("description") or ""),
        confidence=confidence,
        source_chunk_ids=source_chunk_ids,
    )
    entities.append(entity)
    entity_lookup[key] = entity
    return entity

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from src.rag.kg.ids import stable_hash
from src.rag.kg.relation_types import normalize_relation_type
from src.rag.kg.schema import CanonicalKG


class Neo4jWriter:
    def __init__(self, driver) -> None:
        self._driver = driver

    def write(self, kg: CanonicalKG) -> None:
        with self._driver.session() as session:
            session.execute_write(self._merge_document, kg)

    @staticmethod
    def _merge_document(tx, kg: CanonicalKG) -> None:
        indexed_at = _indexed_at()
        _upsert_document(tx, kg, indexed_at)
        _clear_existing_doc_graph(tx, kg.document.doc_id)
        _upsert_chunks(tx, kg, indexed_at)
        entities = [_entity_params(entity) for entity in kg.entities]
        _upsert_entities(tx, entities, indexed_at)
        _upsert_mentions(tx, kg.document.doc_id, entities)
        _upsert_relations(tx, kg, indexed_at)


def _upsert_document(tx: Any, kg: CanonicalKG, indexed_at: str) -> None:
    document = kg.document
    tx.run(
        "MERGE (d:Document {doc_id: $doc_id}) "
        "SET d.document_name = $document_name, "
        "d.source_path = $source_path, "
        "d.content_hash = $content_hash, "
        "d.document_type = $document_type, "
        "d.issuer = $issuer, "
        "d.issued_date = $issued_date, "
        "d.effective_date = $effective_date, "
        "d.metadata_json = $metadata_json, "
        "d.indexed_at = $indexed_at",
        doc_id=document.doc_id,
        document_name=document.document_name,
        source_path=document.source_path,
        content_hash=document.content_hash,
        document_type=document.document_type,
        issuer=document.issuer,
        issued_date=document.issued_date,
        effective_date=document.effective_date,
        metadata_json=_metadata_json(document.metadata),
        indexed_at=indexed_at,
    )


def _upsert_chunks(tx: Any, kg: CanonicalKG, indexed_at: str) -> None:
    tx.run(
        "MATCH (d:Document {doc_id: $doc_id}) "
        "UNWIND $chunks AS chunk "
        "MERGE (c:Chunk {doc_id: $doc_id, chunk_id: chunk.chunk_id}) "
        "SET c.doc_id = $doc_id, "
        "c.content = chunk.content, "
        "c.legal_path = chunk.legal_path, "
        "c.page_start = chunk.page_start, "
        "c.page_end = chunk.page_end, "
        "c.chunk_hash = chunk.chunk_hash, "
        "c.level = chunk.level, "
        "c.is_table = chunk.is_table, "
        "c.embedding_text = chunk.embedding_text, "
        "c.embedding = chunk.embedding, "
        "c.text_part = chunk.text_part, "
        "c.clause_no = chunk.clause_no, "
        "c.point_label = chunk.point_label, "
        "c.keywords = chunk.keywords, "
        "c.document_name = chunk.document_name, "
        "c.source_path = chunk.source_path, "
        "c.decision_no = chunk.decision_no, "
        "c.issued_date = chunk.issued_date, "
        "c.chapter = chunk.chapter, "
        "c.article = chunk.article, "
        "c.chunking_strategy = chunk.chunking_strategy, "
        "c.table_id = chunk.table_id, "
        "c.table_kind = chunk.table_kind, "
        "c.merged_from_fragments = chunk.merged_from_fragments, "
        "c.n_cols = chunk.n_cols, "
        "c.pages = chunk.pages, "
        "c.chunk_type = chunk.chunk_type, "
        "c.audience = chunk.audience, "
        "c.topics = chunk.topics, "
        "c.summary = chunk.summary, "
        "c.evidence_text = chunk.evidence_text, "
        "c.confidence = chunk.confidence, "
        "c.metadata_json = chunk.metadata_json, "
        "c.indexed_at = $indexed_at "
        "MERGE (d)-[:HAS_CHUNK]->(c)",
        doc_id=kg.document.doc_id,
        chunks=[_chunk_params(chunk) for chunk in kg.chunks],
        indexed_at=indexed_at,
    )


def _upsert_entities(tx: Any, entities: list[dict[str, Any]], indexed_at: str) -> None:
    tx.run(
        "UNWIND $entities AS entity "
        "MERGE (e:Entity {entity_id: entity.entity_id}) "
        "ON CREATE SET e.name = entity.name, "
        "e.normalized_name = entity.normalized_name, "
        "e.entity_type = entity.entity_type, "
        "e.aliases = entity.aliases, "
        "e.description = entity.description, "
        "e.confidence = entity.confidence, "
        "e.source_chunk_ids = entity.source_chunk_ids, "
        "e.metadata_json = entity.metadata_json, "
        "e.indexed_at = $indexed_at "
        "SET e.last_indexed_at = $indexed_at",
        entities=entities,
        indexed_at=indexed_at,
    )


def _upsert_mentions(tx: Any, doc_id: str, entities: list[dict[str, Any]]) -> None:
    tx.run(
        "UNWIND $entities AS entity "
        "MATCH (e:Entity {entity_id: entity.entity_id}) "
        "UNWIND entity.source_chunk_ids AS chunk_id "
        "MATCH (c:Chunk {doc_id: $doc_id, chunk_id: chunk_id}) "
        "MERGE (c)-[:MENTIONS]->(e)",
        doc_id=doc_id,
        entities=entities,
    )


def _upsert_relations(tx: Any, kg: CanonicalKG, indexed_at: str) -> None:
    for relation_type, relations in _relations_by_type(kg.relations).items():
        tx.run(
            "UNWIND $relations AS relation "
            "MATCH (source:Entity {entity_id: relation.source_entity_id}) "
            "MATCH (target:Entity {entity_id: relation.target_entity_id}) "
            f"MERGE (source)-[r:{relation_type} {{"
            "doc_id: $doc_id, "
            "relation_key: relation.relation_key"
            "}]->(target) "
            "SET r.doc_id = $doc_id, "
            "r.relation_key = relation.relation_key, "
            "r.relation_type = relation.relation_type, "
            "r.target_entity_id = relation.target_entity_id, "
            "r.description = relation.description, "
            "r.source_chunk_ids = relation.source_chunk_ids, "
            "r.keywords = relation.keywords, "
            "r.weight = relation.weight, "
            "r.evidence_text = relation.evidence_text, "
            "r.confidence = relation.confidence, "
            "r.metadata_json = relation.metadata_json, "
            "r.indexed_at = $indexed_at",
            doc_id=kg.document.doc_id,
            relations=relations,
            indexed_at=indexed_at,
        )


def _clear_existing_doc_graph(tx: Any, doc_id: str) -> None:
    tx.run(
        "MATCH (d:Document {doc_id: $doc_id}) "
        "OPTIONAL MATCH (d)-[:HAS_CHUNK]->(chunk:Chunk) "
        "WITH collect(chunk) AS chunks "
        "OPTIONAL MATCH ()-[relation]->() "
        "WHERE relation.doc_id = $doc_id "
        "DELETE relation "
        "WITH chunks "
        "UNWIND chunks AS chunk "
        "DETACH DELETE chunk",
        doc_id=doc_id,
    )


def _chunk_params(chunk) -> dict[str, Any]:
    metadata = chunk.metadata
    return {
        "chunk_id": chunk.chunk_id,
        "content": chunk.content,
        "legal_path": chunk.legal_path,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "chunk_hash": chunk.chunk_hash,
        "level": chunk.level,
        "is_table": chunk.is_table,
        "embedding_text": chunk.embedding_text,
        "embedding": list(chunk.embedding),
        "text_part": chunk.text_part,
        "clause_no": chunk.clause_no,
        "point_label": chunk.point_label,
        "keywords": list(chunk.keywords),
        "document_name": _metadata_value(metadata, "document_name"),
        "source_path": _metadata_value(metadata, "source_path"),
        "decision_no": _metadata_value(metadata, "decision_no"),
        "issued_date": _metadata_value(metadata, "issued_date"),
        "chapter": _metadata_value(metadata, "chapter"),
        "article": _metadata_value(metadata, "article"),
        "chunking_strategy": _metadata_value(metadata, "chunking_strategy"),
        "table_id": _metadata_value(metadata, "table_id"),
        "table_kind": _metadata_value(metadata, "table_kind"),
        "merged_from_fragments": _metadata_value(metadata, "merged_from_fragments"),
        "n_cols": _metadata_value(metadata, "n_cols"),
        "pages": _metadata_list(metadata, "pages"),
        "chunk_type": _metadata_value(metadata, "chunk_type"),
        "audience": _metadata_list(metadata, "audience"),
        "topics": _metadata_list(metadata, "topics"),
        "summary": _metadata_value(metadata, "summary"),
        "evidence_text": _metadata_value(metadata, "evidence_text"),
        "confidence": _metadata_value(metadata, "confidence"),
        "metadata_json": _metadata_json(metadata),
    }


def _entity_params(entity) -> dict[str, Any]:
    return {
        "entity_id": entity.entity_id,
        "name": entity.name,
        "normalized_name": entity.normalized_name,
        "entity_type": entity.entity_type,
        "aliases": list(entity.aliases),
        "description": entity.description,
        "confidence": entity.confidence,
        "source_chunk_ids": list(entity.source_chunk_ids),
        "metadata_json": _metadata_json(entity.metadata),
    }


def _relations_by_type(relations) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for relation in relations:
        params = _relation_params(relation)
        grouped.setdefault(params["relation_type"], []).append(params)
    return grouped


def _relation_params(relation) -> dict[str, Any]:
    source_chunk_ids = sorted(set(relation.source_chunk_ids))
    relation_type = normalize_relation_type(relation.relation_type)
    return {
        "relation_key": stable_hash(
            "|".join(
                (
                    relation.source_entity_id,
                    relation.target_entity_id,
                    relation_type,
                    "\n".join(source_chunk_ids),
                    relation.evidence_text,
                )
            )
        ),
        "source_entity_id": relation.source_entity_id,
        "target_entity_id": relation.target_entity_id,
        "relation_type": relation_type,
        "description": relation.description,
        "source_chunk_ids": source_chunk_ids,
        "keywords": list(relation.keywords),
        "weight": relation.weight,
        "evidence_text": relation.evidence_text,
        "confidence": relation.confidence,
        "metadata_json": _metadata_json(relation.metadata),
    }


def _indexed_at() -> str:
    return datetime.now(timezone.utc).isoformat()


def _metadata_json(metadata: dict[str, Any]) -> str:
    return json.dumps(metadata, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def _metadata_value(metadata: dict[str, Any], key: str) -> Any:
    value = metadata.get(key)
    if isinstance(value, dict):
        return _metadata_json(value)
    return value


def _metadata_list(metadata: dict[str, Any], key: str) -> list[Any]:
    value = metadata.get(key)
    if value is None:
        return []
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, list):
        return value
    return [value]

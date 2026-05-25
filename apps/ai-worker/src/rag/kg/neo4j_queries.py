from __future__ import annotations

from typing import Any

from src.rag.kg.relation_types import SEMANTIC_RELATION_TYPES


def validate_document_counts(driver: Any, doc_id: str) -> dict[str, int]:
    with driver.session() as session:
        record = session.run(
            "MATCH (d:Document {doc_id: $doc_id}) "
            "OPTIONAL MATCH (d)-[:HAS_CHUNK]->(c:Chunk) "
            "WITH d, collect(DISTINCT c) AS chunks, collect(DISTINCT c.chunk_id) AS chunk_ids "
            "OPTIONAL MATCH (mentioned_chunk:Chunk)-[:MENTIONS]->(e:Entity) "
            "WHERE mentioned_chunk.doc_id = $doc_id AND mentioned_chunk.chunk_id IN chunk_ids "
            "WITH d, chunks, chunk_ids, collect(DISTINCT e) AS entities "
            "OPTIONAL MATCH (:Entity)-[r]->(:Entity) "
            "WHERE r.doc_id = $doc_id AND type(r) IN $semantic_relation_types "
            "RETURN count(DISTINCT d) AS documents, "
            "size(chunks) AS chunks, "
            "size([chunk IN chunks WHERE chunk.is_table]) AS tables, "
            "size(entities) AS entities, "
            "count(DISTINCT r) AS relations",
            doc_id=doc_id,
            semantic_relation_types=list(SEMANTIC_RELATION_TYPES),
        ).single()
    if record is None:
        return {"documents": 0, "chunks": 0, "tables": 0, "entities": 0, "relations": 0}
    return {
        "documents": int(record["documents"]),
        "chunks": int(record["chunks"]),
        "tables": int(record["tables"]),
        "entities": int(record["entities"]),
        "relations": int(record["relations"]),
    }

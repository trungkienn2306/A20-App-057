from __future__ import annotations

import asyncio
import re
from typing import Any

from src.rag.config import RagSettings
from src.rag.retrieval.models import RetrievedChunk

LUCENE_SPECIAL_RE = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/])')


class Neo4jRetrievalStore:
    def __init__(self, driver: Any) -> None:
        self._driver = driver

    def close(self) -> None:
        close = getattr(self._driver, "close", None)
        if callable(close):
            close()

    @classmethod
    def from_settings(cls, settings: RagSettings) -> Neo4jRetrievalStore:
        try:
            from neo4j import GraphDatabase
        except ImportError as exc:
            raise RuntimeError("neo4j package is required for RAG retrieval") from exc
        driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))
        return cls(driver)

    async def vector_search(self, embedding: list[float], top_k: int) -> list[RetrievedChunk]:
        if not embedding or top_k <= 0:
            return []
        return await asyncio.to_thread(self._vector_search_sync, embedding, top_k)

    async def fulltext_search(self, query: str, top_k: int) -> list[RetrievedChunk]:
        safe_query = sanitize_fulltext_query(query)
        if not safe_query or top_k <= 0:
            return []
        return await asyncio.to_thread(self._fulltext_search_sync, safe_query, top_k)

    async def match_entities(self, query: str, top_k: int) -> list[str]:
        query_text = " ".join(query.strip().split())
        if not query_text or top_k <= 0:
            return []
        return await asyncio.to_thread(self._match_entities_sync, query_text, top_k)

    async def semantic_match_entities(self, embedding: list[float], top_k: int) -> list[str]:
        if not embedding or top_k <= 0:
            return []
        return await asyncio.to_thread(self._semantic_match_entities_sync, embedding, top_k)

    async def relation_search(self, entity_ids: list[str], top_k: int) -> list[dict[str, Any]]:
        if not entity_ids or top_k <= 0:
            return []
        return await asyncio.to_thread(self._relation_search_sync, entity_ids, top_k)

    def _vector_search_sync(self, embedding: list[float], top_k: int) -> list[RetrievedChunk]:
        query = """
        MATCH (node:Chunk)
          SEARCH node IN (
            VECTOR INDEX chunk_embedding
            FOR $embedding
            LIMIT $top_k
          ) SCORE AS score
        RETURN node, score
        ORDER BY score DESC
        """
        with self._driver.session() as session:
            rows = session.run(query, embedding=embedding, top_k=top_k).data()
        return [_chunk_from_row(row, "vector") for row in rows]

    def _fulltext_search_sync(self, query_text: str, top_k: int) -> list[RetrievedChunk]:
        query = """
        CALL db.index.fulltext.queryNodes('chunk_fulltext', $query_text, {limit: $top_k})
        YIELD node, score
        RETURN node, score
        ORDER BY score DESC
        """
        with self._driver.session() as session:
            rows = session.run(query, query_text=query_text, top_k=top_k).data()
        return [_chunk_from_row(row, "fulltext") for row in rows]

    def _match_entities_sync(self, query_text: str, top_k: int) -> list[str]:
        query = """
        MATCH (entity:Entity)
        WHERE toLower(entity.name) CONTAINS toLower($query_text)
           OR toLower(entity.normalized_name) CONTAINS toLower($query_text)
           OR any(alias IN coalesce(entity.aliases, []) WHERE toLower(alias) CONTAINS toLower($query_text))
        RETURN entity.entity_id AS entity_id
        LIMIT $top_k
        """
        with self._driver.session() as session:
            rows = session.run(query, query_text=query_text, top_k=top_k).data()
        return [str(row.get("entity_id")) for row in rows if row.get("entity_id")]

    def _semantic_match_entities_sync(self, embedding: list[float], top_k: int) -> list[str]:
        query = """
        MATCH (entity:Entity)
          SEARCH entity IN (
            VECTOR INDEX entity_embedding
            FOR $embedding
            LIMIT $top_k
          ) SCORE AS score
        RETURN entity.entity_id AS entity_id, score
        ORDER BY score DESC
        """
        with self._driver.session() as session:
            rows = session.run(query, embedding=embedding, top_k=top_k).data()
        return [str(row.get("entity_id")) for row in rows if row.get("entity_id")]

    def _relation_search_sync(self, entity_ids: list[str], top_k: int) -> list[dict[str, Any]]:
        query = """
        MATCH (source:Entity)-[relation]->(target:Entity)
        WHERE source.entity_id IN $entity_ids OR target.entity_id IN $entity_ids
        RETURN source, relation, target, type(relation) AS relation_type
        ORDER BY coalesce(relation.confidence, 1.0) DESC, coalesce(relation.weight, 1.0) DESC
        LIMIT $top_k
        """
        with self._driver.session() as session:
            return session.run(query, entity_ids=entity_ids, top_k=top_k).data()


def sanitize_fulltext_query(query: str) -> str:
    terms = [term for term in re.split(r"\s+", query.strip()) if term]
    escaped = [LUCENE_SPECIAL_RE.sub(r"\\\1", term) for term in terms[:16]]
    return " ".join(escaped)


def _chunk_from_row(row: dict[str, Any], source: str) -> RetrievedChunk:
    node = row.get("node") or {}
    get = node.get if hasattr(node, "get") else lambda key, default=None: getattr(node, key, default)
    return RetrievedChunk(
        chunk_id=str(get("chunk_id", "")),
        content=str(get("content", "")),
        score=float(row.get("score") or 0.0),
        source=source,
        document_name=str(get("document_name", "")),
        legal_path=str(get("legal_path", "")),
        page_start=_optional_int(get("page_start")),
        page_end=_optional_int(get("page_end")),
        embedding_text=str(get("embedding_text", "")),
        summary=str(get("summary", "")),
        metadata={"source_path": get("source_path")},
    )


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)

from __future__ import annotations

from typing import Any


NEO4J_INDEX_QUERIES: tuple[str, ...] = (
    "CREATE CONSTRAINT document_doc_id IF NOT EXISTS FOR (d:Document) REQUIRE d.doc_id IS UNIQUE",
    "CREATE CONSTRAINT chunk_chunk_id IF NOT EXISTS FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE",
    "CREATE CONSTRAINT entity_entity_id IF NOT EXISTS FOR (e:Entity) REQUIRE e.entity_id IS UNIQUE",
    "CREATE FULLTEXT INDEX chunk_fulltext IF NOT EXISTS FOR (c:Chunk) ON EACH [c.content, c.legal_path, c.keywords]",
    "CREATE FULLTEXT INDEX entity_fulltext IF NOT EXISTS FOR (e:Entity) ON EACH [e.name, e.aliases, e.description]",
)


def setup_indexes(driver: Any, embedding_dimension: int = 3072) -> None:
    if not isinstance(embedding_dimension, int) or embedding_dimension <= 0:
        raise ValueError("embedding_dimension must be a positive integer")
    queries = (
        *NEO4J_INDEX_QUERIES,
        _vector_index_query("chunk_embedding", "Chunk", "c", embedding_dimension),
        _vector_index_query("entity_embedding", "Entity", "e", embedding_dimension),
    )
    with driver.session() as session:
        for query in queries:
            session.run(query)


def _vector_index_query(
    index_name: str,
    label: str,
    variable: str,
    embedding_dimension: int,
) -> str:
    return (
        f"CREATE VECTOR INDEX {index_name} IF NOT EXISTS FOR ({variable}:{label}) "
        f"ON ({variable}.embedding) OPTIONS {{indexConfig: {{"
        f"`vector.dimensions`: {embedding_dimension}, "
        "`vector.similarity_function`: 'cosine'}}"
    )

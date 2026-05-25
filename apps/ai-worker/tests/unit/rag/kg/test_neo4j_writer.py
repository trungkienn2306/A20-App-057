from __future__ import annotations

from src.rag.kg.neo4j_writer import Neo4jWriter, _chunk_params, _relation_params
from src.rag.kg.schema import CanonicalKG, Chunk, Entity, Relation, SourceDocument


class FakeTx:
    def __init__(self) -> None:
        self.queries: list[str] = []
        self.params: list[dict] = []

    def run(self, query: str, **kwargs) -> None:
        self.queries.append(query)
        self.params.append(kwargs)


def test_writer_clears_existing_doc_graph_before_reingest() -> None:
    tx = FakeTx()
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Sinh viên được khen thưởng.",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="chunk_hash",
            ),
        ),
    )

    Neo4jWriter._merge_document(tx, kg)

    cleanup_index = next(
        index
        for index, query in enumerate(tx.queries)
        if "DETACH DELETE chunk" in query and "relation.doc_id = $doc_id" in query
    )
    chunk_merge_index = next(
        index for index, query in enumerate(tx.queries) if "MERGE (c:Chunk" in query
    )
    assert cleanup_index < chunk_merge_index
    assert "MATCH (d:Document {doc_id: $doc_id})" in tx.queries[cleanup_index]
    assert "OPTIONAL MATCH (d)-[:HAS_CHUNK]->(chunk:Chunk)" in tx.queries[cleanup_index]
    assert "relation.doc_id = $doc_id" in tx.queries[cleanup_index]
    assert "type(relation) IN $semantic_relation_types" not in tx.queries[cleanup_index]


def test_writer_does_not_overwrite_existing_global_entity_metadata() -> None:
    tx = FakeTx()
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(),
    )

    Neo4jWriter._merge_document(tx, kg)

    entity_query = next(query for query in tx.queries if "MERGE (e:Entity" in query)
    assert "ON CREATE SET e.name = entity.name" in entity_query
    assert " MERGE (e:Entity {entity_id: entity.entity_id}) SET " not in entity_query


def test_writer_scopes_relations_by_document_id() -> None:
    tx = FakeTx()
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(),
        relations=(
            Relation(
                source_entity_id="entity_1",
                target_entity_id="entity_2",
                relation_type="APPLIES_TO",
                description="A liên quan B",
                source_chunk_ids=("chunk_1",),
                evidence_text="A liên quan B",
                confidence=0.9,
            ),
        ),
    )

    Neo4jWriter._merge_document(tx, kg)

    relation_query = next(query for query in tx.queries if "MERGE (source)-[r:APPLIES_TO" in query)
    assert "MERGE (source)-[r:RELATES_TO" not in relation_query
    assert "doc_id: $doc_id" in relation_query
    assert "r.doc_id = $doc_id" in relation_query
    assert "relation_key: relation.relation_key" in relation_query


def test_writer_falls_back_unknown_relation_type_to_relates_to() -> None:
    tx = FakeTx()
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(),
        relations=(
            Relation(
                source_entity_id="entity_1",
                target_entity_id="entity_2",
                relation_type="MADE_UP_TYPE",
                description="A liên quan B",
                source_chunk_ids=("chunk_1",),
                evidence_text="A liên quan B",
                confidence=0.9,
            ),
        ),
    )

    Neo4jWriter._merge_document(tx, kg)

    relation_query = next(query for query in tx.queries if "MERGE (source)-[r:" in query)
    relation_params = _relation_params(kg.relations[0])
    assert "MERGE (source)-[r:RELATES_TO" in relation_query
    assert relation_params["relation_type"] == "RELATES_TO"


def test_writer_scopes_chunk_and_mention_matches_by_document_id() -> None:
    tx = FakeTx()
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Sinh viên được khen thưởng.",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="chunk_hash",
            ),
        ),
    )

    Neo4jWriter._merge_document(tx, kg)

    chunk_query = next(query for query in tx.queries if "MERGE (c:Chunk" in query)
    mention_query = next(query for query in tx.queries if "MERGE (c)-[:MENTIONS]->(e)" in query)
    assert "MERGE (c:Chunk {doc_id: $doc_id, chunk_id: chunk.chunk_id})" in chunk_query
    assert "MATCH (c:Chunk {doc_id: $doc_id, chunk_id: chunk_id})" in mention_query


def test_writer_persists_document_chunk_entity_and_relation_metadata() -> None:
    tx = FakeTx()
    kg = CanonicalKG(
        document=SourceDocument(
            "doc_1",
            "doc.md",
            "data/UET_DOC/doc.md",
            "hash",
            document_type="quy_dinh",
            issuer="UET",
            issued_date="2025-01-01",
            effective_date="2025-02-01",
            metadata={"scope": "Sinh viên", "confidence": 0.8},
        ),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Sinh viên được khen thưởng.",
                legal_path="Chương I > Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="chunk_hash",
                level="clause",
                embedding_text="Điều 1\nTóm tắt\nSinh viên được khen thưởng.",
                embedding=(0.1, 0.2),
                text_part=2,
                keywords=("khen thưởng",),
                metadata={
                    "document_name": "doc.md",
                    "source_path": "data/UET_DOC/doc.md",
                    "chapter": "Chương I",
                    "article": "Điều 1",
                    "chunk_type": "requirement",
                    "audience": ["student"],
                    "topics": ["khen thưởng"],
                    "summary": "Điều kiện khen thưởng sinh viên",
                    "confidence": 0.9,
                },
            ),
        ),
        entities=(
            Entity(
                entity_id="entity_1",
                name="Sinh viên",
                normalized_name="sinh vien",
                entity_type="audience",
                aliases=("SV",),
                description="Người học",
                confidence=0.95,
                source_chunk_ids=("chunk_1",),
                metadata={"origin": "llm"},
            ),
        ),
        relations=(
            Relation(
                source_entity_id="entity_1",
                target_entity_id="entity_2",
                relation_type="APPLIES_TO",
                description="Áp dụng cho sinh viên",
                source_chunk_ids=("chunk_1",),
                keywords=("áp dụng",),
                weight=0.7,
                evidence_text="áp dụng cho sinh viên",
                confidence=0.88,
                metadata={"origin": "llm"},
            ),
        ),
    )

    Neo4jWriter._merge_document(tx, kg)

    document_query = tx.queries[0]
    document_params = tx.params[0]
    chunk_query = next(query for query in tx.queries if "MERGE (c:Chunk" in query)
    chunk_params = next(params for query, params in zip(tx.queries, tx.params) if "MERGE (c:Chunk" in query)
    entity_query = next(query for query in tx.queries if "MERGE (e:Entity" in query)
    entity_params = next(params for query, params in zip(tx.queries, tx.params) if "MERGE (e:Entity" in query)
    relation_query = next(query for query in tx.queries if "MERGE (source)-[r:APPLIES_TO" in query)
    relation_params = next(params for query, params in zip(tx.queries, tx.params) if "MERGE (source)-[r:APPLIES_TO" in query)

    assert "d.document_type = $document_type" in document_query
    assert "d.metadata_json = $metadata_json" in document_query
    assert "d.indexed_at = $indexed_at" in document_query
    assert document_params["document_type"] == "quy_dinh"
    assert document_params["metadata_json"] == '{"confidence":0.8,"scope":"Sinh viên"}'
    assert document_params["indexed_at"]

    assert "c.level = chunk.level" in chunk_query
    assert "c.embedding = chunk.embedding" in chunk_query
    assert "c.metadata_json = chunk.metadata_json" in chunk_query
    assert "c.indexed_at = $indexed_at" in chunk_query
    assert chunk_params["chunks"][0]["embedding"] == [0.1, 0.2]
    assert chunk_params["chunks"][0]["chunk_type"] == "requirement"
    assert chunk_params["chunks"][0]["keywords"] == ["khen thưởng"]
    assert chunk_params["chunks"][0]["metadata_json"]

    assert "e.source_chunk_ids = entity.source_chunk_ids" in entity_query
    assert "e.metadata_json = entity.metadata_json" in entity_query
    assert "e.indexed_at = $indexed_at" in entity_query
    assert entity_params["entities"][0]["metadata_json"] == '{"origin":"llm"}'

    assert "r.keywords = relation.keywords" in relation_query
    assert "r.metadata_json = relation.metadata_json" in relation_query
    assert "r.indexed_at = $indexed_at" in relation_query
    assert relation_params["relations"][0]["keywords"] == ["áp dụng"]
    assert relation_params["relations"][0]["metadata_json"] == '{"origin":"llm"}'


def test_chunk_params_flattens_queryable_metadata_fields() -> None:
    chunk = Chunk(
        chunk_id="chunk_1",
        doc_id="doc_1",
        content="Bảng khen thưởng",
        legal_path="Điều 1",
        page_start=2,
        page_end=3,
        chunk_hash="hash",
        level="table",
        is_table=True,
        keywords=("bảng",),
        metadata={
            "chapter": "Chương I",
            "article": "Điều 1",
            "table_id": "table_1",
            "table_kind": "markdown",
            "merged_from_fragments": 2,
            "n_cols": 3,
            "pages": [2, 3],
            "chunk_type": "table",
            "audience": ["student"],
            "topics": ["khen thưởng"],
            "summary": "Bảng mức khen thưởng",
            "confidence": 0.91,
        },
    )

    params = _chunk_params(chunk)

    assert params["level"] == "table"
    assert params["keywords"] == ["bảng"]
    assert params["table_id"] == "table_1"
    assert params["pages"] == [2, 3]
    assert params["chunk_type"] == "table"
    assert params["audience"] == ["student"]
    assert params["topics"] == ["khen thưởng"]
    assert params["metadata_json"]


def test_writer_preserves_multiple_evidence_edges_for_same_relation() -> None:
    tx = FakeTx()
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(),
        relations=(
            Relation(
                source_entity_id="entity_1",
                target_entity_id="entity_2",
                relation_type="RELATES_TO",
                description="A liên quan B",
                source_chunk_ids=("chunk_1",),
                evidence_text="Bằng chứng 1",
                confidence=0.9,
            ),
            Relation(
                source_entity_id="entity_1",
                target_entity_id="entity_2",
                relation_type="RELATES_TO",
                description="A liên quan B",
                source_chunk_ids=("chunk_2",),
                evidence_text="Bằng chứng 2",
                confidence=0.8,
            ),
        ),
    )

    params = [_relation_params(relation) for relation in kg.relations]

    assert params[0]["relation_key"] != params[1]["relation_key"]


def test_relation_key_is_stable_for_reordered_source_chunks() -> None:
    first = Relation(
        source_entity_id="entity_1",
        target_entity_id="entity_2",
        relation_type="RELATES_TO",
        description="A liên quan B",
        source_chunk_ids=("chunk_1", "chunk_2"),
        evidence_text="Bằng chứng",
        confidence=0.9,
    )
    second = Relation(
        source_entity_id="entity_1",
        target_entity_id="entity_2",
        relation_type="RELATES_TO",
        description="A liên quan B",
        source_chunk_ids=("chunk_2", "chunk_1"),
        evidence_text="Bằng chứng",
        confidence=0.9,
    )

    assert _relation_params(first)["relation_key"] == _relation_params(second)["relation_key"]

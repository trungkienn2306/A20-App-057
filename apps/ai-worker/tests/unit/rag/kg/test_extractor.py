from __future__ import annotations

import json

import pytest

from src.rag.kg.extractor import MAX_ENTITIES, MAX_RELATIONS, extract_knowledge_graph
from src.rag.kg.schema import CanonicalKG, Chunk, SourceDocument


class FakeLLM:
    def __init__(self, response: object | list[object]) -> None:
        self.responses = response if isinstance(response, list) else [response]
        self.prompts: list[str] = []

    async def ainvoke(self, prompt: str):
        self.prompts.append(prompt)
        response = self.responses[len(self.prompts) - 1]
        return type("Message", (), {"content": json.dumps(response, ensure_ascii=False)})()


def _chunk(chunk_id: str) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        doc_id="doc_1",
        content=f"Nội dung {chunk_id}.",
        legal_path=f"Điều {chunk_id}",
        page_start=1,
        page_end=1,
        chunk_hash=f"hash_{chunk_id}",
    )


def _entity_payload(
    name: str,
    chunk_id: str,
    aliases: list[str] | None = None,
    description: str = "Extracted entity.",
    confidence: float = 0.9,
) -> dict:
    return {
        "name": name,
        "entity_type": "topic",
        "aliases": aliases or [],
        "description": description,
        "source_chunk_ids": [chunk_id],
        "confidence": confidence,
    }


@pytest.mark.asyncio
async def test_extract_knowledge_graph_adds_entities_and_relations() -> None:
    kg = CanonicalKG(
        document=SourceDocument(
            doc_id="doc_1",
            document_name="doc.md",
            source_path="data/UET_DOC/doc.md",
            content_hash="hash",
        ),
        chunks=(
            Chunk(
                chunk_id="chunk_1",
                doc_id="doc_1",
                content="Sinh viên được khen thưởng.",
                legal_path="Điều 1",
                page_start=1,
                page_end=1,
                chunk_hash="hash",
            ),
        ),
    )
    llm = FakeLLM(
        {
            "entities": [
                {
                    "name": "Sinh viên",
                    "entity_type": "audience",
                    "aliases": ["SV"],
                    "description": "Người học đại học hệ chính quy.",
                    "source_chunk_ids": ["chunk_1"],
                    "confidence": 0.9,
                },
                {
                    "name": "Khen thưởng",
                    "entity_type": "topic",
                    "aliases": [],
                    "description": "Hoạt động ghi nhận thành tích.",
                    "source_chunk_ids": ["chunk_1"],
                    "confidence": 0.9,
                },
            ],
            "relations": [
                {
                    "source_entity_name": "Khen thưởng",
                    "source_entity_type": "topic",
                    "target_entity_name": "Sinh viên",
                    "target_entity_type": "audience",
                    "relation_type": "APPLIES_TO",
                    "description": "Khen thưởng áp dụng cho sinh viên.",
                    "source_chunk_ids": ["chunk_1"],
                    "evidence_text": "Sinh viên được khen thưởng.",
                    "confidence": 0.88,
                }
            ],
        }
    )

    extracted = await extract_knowledge_graph(kg, llm)

    assert len(extracted.entities) == 2
    assert len(extracted.relations) == 1
    assert extracted.entities[0].entity_id.startswith("entity_")
    assert extracted.relations[0].relation_type == "APPLIES_TO"


@pytest.mark.asyncio
async def test_extract_knowledge_graph_batches_all_chunks() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=tuple(_chunk(f"chunk_{index}") for index in range(1, 15)),
    )
    llm = FakeLLM(
        [
            {
                "entities": [
                    {
                        "name": "Entity 1",
                        "entity_type": "topic",
                        "aliases": [],
                        "description": "Extracted from first batch.",
                        "source_chunk_ids": ["chunk_1"],
                        "confidence": 0.9,
                    }
                ],
                "relations": [],
            },
            {
                "entities": [
                    {
                        "name": "Entity 2",
                        "entity_type": "topic",
                        "aliases": [],
                        "description": "Extracted from second batch.",
                        "source_chunk_ids": ["chunk_6"],
                        "confidence": 0.9,
                    }
                ],
                "relations": [],
            },
            {
                "entities": [
                    {
                        "name": "Entity 3",
                        "entity_type": "topic",
                        "aliases": [],
                        "description": "Extracted from final batch.",
                        "source_chunk_ids": ["chunk_14"],
                        "confidence": 0.9,
                    }
                ],
                "relations": [],
            },
        ]
    )

    extracted = await extract_knowledge_graph(kg, llm, batch_size=5)

    assert len(llm.prompts) == 3
    assert "chunk_id=chunk_1" in llm.prompts[0]
    assert "chunk_id=chunk_6" not in llm.prompts[0]
    assert "chunk_id=chunk_6" in llm.prompts[1]
    assert "chunk_id=chunk_11" not in llm.prompts[1]
    assert "chunk_id=chunk_11" in llm.prompts[2]
    assert "chunk_id=chunk_14" in llm.prompts[2]
    assert [entity.name for entity in extracted.entities] == ["Entity 1", "Entity 2", "Entity 3"]


@pytest.mark.asyncio
async def test_extract_knowledge_graph_caps_entities_per_batch() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"), _chunk("chunk_2")),
    )
    llm = FakeLLM(
        [
            {
                "entities": [
                    _entity_payload(f"Batch 1 Entity {index}", "chunk_1")
                    for index in range(MAX_ENTITIES + 5)
                ],
                "relations": [],
            },
            {
                "entities": [
                    _entity_payload(f"Batch 2 Entity {index}", "chunk_2")
                    for index in range(MAX_ENTITIES + 5)
                ],
                "relations": [],
            },
        ]
    )

    extracted = await extract_knowledge_graph(kg, llm, batch_size=1)
    entity_names = {entity.name for entity in extracted.entities}

    assert len(extracted.entities) == MAX_ENTITIES * 2
    assert f"Batch 1 Entity {MAX_ENTITIES - 1}" in entity_names
    assert f"Batch 1 Entity {MAX_ENTITIES}" not in entity_names
    assert f"Batch 2 Entity {MAX_ENTITIES - 1}" in entity_names
    assert f"Batch 2 Entity {MAX_ENTITIES}" not in entity_names


@pytest.mark.asyncio
async def test_extract_knowledge_graph_skips_llm_when_no_chunks() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(),
    )
    llm = FakeLLM({"entities": [_entity_payload("Unexpected", "chunk_1")], "relations": []})

    extracted = await extract_knowledge_graph(kg, llm)

    assert llm.prompts == []
    assert extracted.entities == ()
    assert extracted.relations == ()


@pytest.mark.asyncio
@pytest.mark.parametrize("batch_size", [0, -1])
async def test_extract_knowledge_graph_rejects_invalid_batch_size(batch_size: int) -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"),),
    )
    llm = FakeLLM({"entities": [], "relations": []})

    with pytest.raises(ValueError, match="batch_size must be positive"):
        await extract_knowledge_graph(kg, llm, batch_size=batch_size)


@pytest.mark.asyncio
async def test_extract_knowledge_graph_rejects_non_object_batch_payload() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"),),
    )
    llm = FakeLLM("not an object")

    with pytest.raises(ValueError, match="LLM JSON response must be an object"):
        await extract_knowledge_graph(kg, llm)


@pytest.mark.asyncio
async def test_extract_knowledge_graph_uses_default_batch_size() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=tuple(_chunk(f"chunk_{index}") for index in range(1, 14)),
    )
    llm = FakeLLM(
        [
            {"entities": [_entity_payload("First batch", "chunk_12")], "relations": []},
            {"entities": [_entity_payload("Second batch", "chunk_13")], "relations": []},
        ]
    )

    extracted = await extract_knowledge_graph(kg, llm)

    assert len(llm.prompts) == 2
    assert "chunk_id=chunk_12" in llm.prompts[0]
    assert "chunk_id=chunk_13" not in llm.prompts[0]
    assert "chunk_id=chunk_13" in llm.prompts[1]
    assert [entity.name for entity in extracted.entities] == ["First batch", "Second batch"]


@pytest.mark.asyncio
async def test_extract_knowledge_graph_merges_duplicate_entities_across_batches() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"), _chunk("chunk_2")),
    )
    llm = FakeLLM(
        [
            {
                "entities": [
                    _entity_payload(
                        "Khen thưởng",
                        "chunk_1",
                        aliases=["Thi đua"],
                        description="Short.",
                        confidence=0.7,
                    )
                ],
                "relations": [],
            },
            {
                "entities": [
                    _entity_payload(
                        "Khen thưởng",
                        "chunk_2",
                        aliases=["Reward"],
                        description="Longer description from later batch.",
                        confidence=0.9,
                    )
                ],
                "relations": [],
            },
        ]
    )

    extracted = await extract_knowledge_graph(kg, llm, batch_size=1)

    assert len(extracted.entities) == 1
    assert extracted.entities[0].aliases == ("Thi đua", "Reward")
    assert extracted.entities[0].description == "Longer description from later batch."
    assert extracted.entities[0].confidence == 0.9
    assert extracted.entities[0].source_chunk_ids == ("chunk_1", "chunk_2")


@pytest.mark.asyncio
async def test_extract_knowledge_graph_rejects_non_list_entity_aliases() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"),),
    )
    llm = FakeLLM(
        {
            "entities": [
                {
                    "name": "Sinh viên",
                    "entity_type": "audience",
                    "aliases": "SV",
                    "description": "Người học.",
                    "source_chunk_ids": ["chunk_1"],
                    "confidence": 0.9,
                }
            ],
            "relations": [],
        }
    )

    with pytest.raises(ValueError, match="aliases"):
        await extract_knowledge_graph(kg, llm)


@pytest.mark.asyncio
async def test_extract_knowledge_graph_rejects_non_string_source_chunk_ids() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"),),
    )
    llm = FakeLLM(
        {
            "entities": [
                {
                    "name": "Sinh viên",
                    "entity_type": "audience",
                    "aliases": [],
                    "description": "Người học.",
                    "source_chunk_ids": [123],
                    "confidence": 0.9,
                }
            ],
            "relations": [],
        }
    )

    with pytest.raises(ValueError, match="source_chunk_ids"):
        await extract_knowledge_graph(kg, llm)


@pytest.mark.asyncio
async def test_extract_knowledge_graph_skips_non_list_relation_source_chunk_ids() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"),),
    )
    llm = FakeLLM(
        {
            "entities": [],
            "relations": [
                {
                    "source_entity_name": "A",
                    "source_entity_type": "topic",
                    "target_entity_name": "B",
                    "target_entity_type": "topic",
                    "relation_type": "RELATES_TO",
                    "description": "A liên quan B",
                    "source_chunk_ids": "chunk_1",
                    "evidence_text": "A liên quan B",
                    "confidence": 0.8,
                }
            ],
        }
    )

    extracted = await extract_knowledge_graph(kg, llm)

    assert extracted.relations == ()


@pytest.mark.asyncio
async def test_extract_knowledge_graph_adds_unknown_relation_endpoint_entity() -> None:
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
    llm = FakeLLM(
        {
            "entities": [
                {
                    "name": "Khen thưởng",
                    "entity_type": "topic",
                    "aliases": [],
                    "description": "Hoạt động ghi nhận thành tích.",
                    "source_chunk_ids": [],
                    "confidence": 0.9,
                }
            ],
            "relations": [
                {
                    "source_entity_name": "Khen thưởng",
                    "source_entity_type": "topic",
                    "target_entity_name": "Sinh viên",
                    "target_entity_type": "audience",
                    "relation_type": "APPLIES_TO",
                    "description": "Khen thưởng áp dụng cho sinh viên.",
                    "source_chunk_ids": ["chunk_1"],
                    "evidence_text": "Sinh viên được xét khen thưởng.",
                    "confidence": 0.8,
                }
            ],
        }
    )

    extracted = await extract_knowledge_graph(kg, llm)

    assert len(extracted.entities) == 2
    assert any(entity.name == "Sinh viên" for entity in extracted.entities)
    assert extracted.entities[1].source_chunk_ids == ("chunk_1",)
    assert len(extracted.relations) == 1


@pytest.mark.asyncio
async def test_extract_knowledge_graph_skips_blank_relation_endpoint() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"),),
    )
    llm = FakeLLM(
        {
            "entities": [],
            "relations": [
                {
                    "source_entity_name": " ",
                    "source_entity_type": "topic",
                    "target_entity_name": "B",
                    "target_entity_type": "topic",
                    "relation_type": "RELATES_TO",
                    "description": "A liên quan B",
                    "source_chunk_ids": ["chunk_1"],
                    "evidence_text": "A liên quan B",
                    "confidence": 0.8,
                }
            ],
        }
    )

    extracted = await extract_knowledge_graph(kg, llm)

    assert extracted.relations == ()


@pytest.mark.asyncio
async def test_extract_knowledge_graph_skips_relation_without_valid_source_chunks() -> None:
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
    llm = FakeLLM(
        {
            "entities": [],
            "relations": [
                {
                    "source_entity_name": "A",
                    "source_entity_type": "topic",
                    "target_entity_name": "B",
                    "target_entity_type": "topic",
                    "relation_type": "RELATES_TO",
                    "description": "A liên quan B",
                    "source_chunk_ids": ["missing_chunk"],
                    "evidence_text": "A liên quan B",
                    "confidence": 0.8,
                }
            ],
        }
    )

    extracted = await extract_knowledge_graph(kg, llm)

    assert extracted.relations == ()


@pytest.mark.asyncio
async def test_extract_knowledge_graph_caps_relations_per_batch() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"), _chunk("chunk_2")),
    )
    llm = FakeLLM(
        [
            {
                "entities": [],
                "relations": [
                    {
                        "source_entity_name": "A",
                        "source_entity_type": "topic",
                        "target_entity_name": "B",
                        "target_entity_type": "topic",
                        "relation_type": "RELATES_TO",
                        "description": "A liên quan B",
                        "source_chunk_ids": ["chunk_1"],
                        "evidence_text": f"Batch 1 relation {index}",
                        "confidence": 0.8,
                    }
                    for index in range(MAX_RELATIONS + 5)
                ],
            },
            {
                "entities": [],
                "relations": [
                    {
                        "source_entity_name": "A",
                        "source_entity_type": "topic",
                        "target_entity_name": "B",
                        "target_entity_type": "topic",
                        "relation_type": "RELATES_TO",
                        "description": "A liên quan B",
                        "source_chunk_ids": ["chunk_2"],
                        "evidence_text": f"Batch 2 relation {index}",
                        "confidence": 0.8,
                    }
                    for index in range(MAX_RELATIONS + 5)
                ],
            },
        ]
    )

    extracted = await extract_knowledge_graph(kg, llm, batch_size=1)
    evidence_texts = {relation.evidence_text for relation in extracted.relations}

    assert len(extracted.relations) == MAX_RELATIONS * 2
    assert f"Batch 1 relation {MAX_RELATIONS - 1}" in evidence_texts
    assert f"Batch 1 relation {MAX_RELATIONS}" not in evidence_texts
    assert f"Batch 2 relation {MAX_RELATIONS - 1}" in evidence_texts
    assert f"Batch 2 relation {MAX_RELATIONS}" not in evidence_texts


@pytest.mark.asyncio
async def test_extract_knowledge_graph_skips_relation_without_evidence() -> None:
    kg = CanonicalKG(
        document=SourceDocument("doc_1", "doc.md", "data/UET_DOC/doc.md", "hash"),
        chunks=(_chunk("chunk_1"),),
    )
    llm = FakeLLM(
        {
            "entities": [],
            "relations": [
                {
                    "source_entity_name": "A",
                    "source_entity_type": "topic",
                    "target_entity_name": "B",
                    "target_entity_type": "topic",
                    "relation_type": "RELATES_TO",
                    "description": "A liên quan B",
                    "source_chunk_ids": ["chunk_1"],
                    "confidence": 0.8,
                }
            ],
        }
    )

    extracted = await extract_knowledge_graph(kg, llm)

    assert extracted.relations == ()

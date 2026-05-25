from __future__ import annotations

from collections.abc import Sequence

from src.rag.kg.relation_types import SEMANTIC_RELATION_TYPES
from src.rag.kg.schema import CanonicalKG, Chunk


def metadata_enrichment_prompt(kg: CanonicalKG) -> str:
    chunk_preview = _chunk_preview(kg.chunks[:12])
    return f"""
Bạn là hệ thống metadata enrichment cho tài liệu pháp quy/đại học tiếng Việt.
Chỉ trả về JSON hợp lệ, không markdown.
Mọi field do LLM suy luận phải có evidence_text và confidence trong [0,1].

Schema:
{{
  "document": {{
    "document_type": "quy_dinh|quy_che|dieu_chinh|khac",
    "scope": "string",
    "issuer": "string",
    "evidence_text": "string",
    "confidence": 0.0
  }},
  "chunks": [{{
    "chunk_id": "string",
    "chunk_type": "definition|procedure|requirement|penalty|table|general",
    "audience": ["student|staff|admin|department"],
    "topics": ["string"],
    "keywords": ["string"],
    "summary": "string",
    "evidence_text": "string",
    "confidence": 0.0
  }}]
}}

Document: {kg.document.document_name}
Chunks:
{chunk_preview}
""".strip()


def extraction_prompt(kg: CanonicalKG, chunks: Sequence[Chunk] | None = None) -> str:
    selected_chunks = kg.chunks if chunks is None else chunks
    chunk_preview = _chunk_preview(selected_chunks)
    relation_whitelist = ", ".join(SEMANTIC_RELATION_TYPES)
    return f"""
Bạn là hệ thống trích xuất knowledge graph cho tài liệu pháp quy/đại học tiếng Việt.
Chỉ trả về JSON hợp lệ, không markdown. Relation bắt buộc có evidence_text.
Chỉ dùng relation_type trong whitelist: {relation_whitelist}.

Schema:
{{
  "entities": [{{
    "name": "string",
    "entity_type": "audience|organization|topic|requirement|penalty|procedure|document|other",
    "aliases": ["string"],
    "description": "string",
    "source_chunk_ids": ["chunk_id"],
    "confidence": 0.0
  }}],
  "relations": [{{
    "source_entity_name": "string",
    "source_entity_type": "string",
    "target_entity_name": "string",
    "target_entity_type": "string",
    "relation_type": "string",
    "description": "string",
    "source_chunk_ids": ["chunk_id"],
    "evidence_text": "string",
    "confidence": 0.0
  }}]
}}

Document: {kg.document.document_name}
Chunks:
{chunk_preview}
""".strip()


def _chunk_preview(chunks: Sequence[Chunk]) -> str:
    rows = []
    for chunk in chunks:
        text = chunk.content.replace("\n", " ")[:1200]
        rows.append(f"- chunk_id={chunk.chunk_id}; legal_path={chunk.legal_path}; text={text}")
    return "\n".join(rows) if rows else "- (no chunks)"

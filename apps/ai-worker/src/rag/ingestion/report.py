from __future__ import annotations

from typing import Any

from src.rag.kg.schema import CanonicalKG


def build_ingest_report(kg: CanonicalKG) -> dict[str, Any]:
    table_count = sum(1 for chunk in kg.chunks if chunk.is_table)
    return {
        "document": kg.document.document_name,
        "source_path": kg.document.source_path,
        "chunks": len(kg.chunks),
        "tables": table_count,
        "text_chunks": len(kg.chunks) - table_count,
        "entities": len(kg.entities),
        "relations": len(kg.relations),
    }

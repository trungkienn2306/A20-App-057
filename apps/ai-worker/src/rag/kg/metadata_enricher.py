from __future__ import annotations

from dataclasses import replace
from typing import Any

from src.rag.kg.schema import CanonicalKG, Chunk
from src.rag.llm.client import parse_json_response
from src.rag.llm.prompts import metadata_enrichment_prompt


async def enrich_metadata(kg: CanonicalKG, llm: Any) -> CanonicalKG:
    response = await llm.ainvoke(metadata_enrichment_prompt(kg))
    payload = parse_json_response(response)
    document_payload = _require_mapping(payload, "document")
    _require_evidence(document_payload, "document")

    chunk_payloads = {
        str(item.get("chunk_id")): item
        for item in payload.get("chunks", [])
        if isinstance(item, dict) and item.get("chunk_id")
    }
    document = replace(
        kg.document,
        document_type=document_payload.get("document_type") or kg.document.document_type,
        issuer=document_payload.get("issuer") or kg.document.issuer,
        metadata={
            **kg.document.metadata,
            "scope": document_payload.get("scope"),
            "evidence_text": document_payload["evidence_text"],
            "confidence": float(document_payload.get("confidence", 0)),
        },
    )
    chunks = tuple(
        _enrich_chunk(chunk, chunk_payloads.get(chunk.chunk_id)) for chunk in kg.chunks
    )
    return CanonicalKG(
        document=document,
        chunks=chunks,
        entities=kg.entities,
        relations=kg.relations,
    )


def _enrich_chunk(chunk: Chunk, payload: dict[str, Any] | None) -> Chunk:
    if payload is None:
        return chunk
    _require_evidence(payload, f"chunk {chunk.chunk_id}")
    keywords = _require_string_list(payload.get("keywords", []), "keywords")
    metadata = {
        **chunk.metadata,
        "chunk_type": payload.get("chunk_type"),
        "audience": list(_require_string_list(payload.get("audience", []), "audience")),
        "topics": list(_require_string_list(payload.get("topics", []), "topics")),
        "summary": payload.get("summary"),
        "evidence_text": payload["evidence_text"],
        "confidence": float(payload.get("confidence", 0)),
    }
    embedding_text = "\n".join(
        part
        for part in (chunk.legal_path, str(payload.get("summary") or ""), chunk.content)
        if part
    )
    return replace(chunk, keywords=keywords, metadata=metadata, embedding_text=embedding_text)


def _require_mapping(payload: dict[str, Any], key: str) -> dict[str, Any]:
    value = payload.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"Missing {key} object in LLM response")
    return value


def _require_string_list(value: Any, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{label} must be a list of strings")
    return tuple(item for item in value if item)


def _require_evidence(payload: dict[str, Any], label: str) -> None:
    if not payload.get("evidence_text"):
        raise ValueError(f"Missing evidence_text for {label}")
    confidence = float(payload.get("confidence", -1))
    if not 0 <= confidence <= 1:
        raise ValueError(f"Invalid confidence for {label}")

from __future__ import annotations

from src.rag.retrieval.models import GraphEvidence, PackedContext, RetrievedChunk


def build_context(
    chunks: list[RetrievedChunk],
    *,
    max_chunks: int,
    graph_evidence: list[GraphEvidence] | None = None,
) -> PackedContext:
    selected = chunks[:max(0, max_chunks)]
    selected_graph_evidence = tuple(graph_evidence or [])
    citations = [chunk.to_citation() for chunk in selected]
    text_parts = _format_text_chunks(selected, label_prefix="T" if selected_graph_evidence else "")
    if not selected_graph_evidence:
        return PackedContext(text="\n\n".join(text_parts), citations=citations)
    graph_parts = [_format_graph_evidence(item, index) for index, item in enumerate(selected_graph_evidence, start=1)]
    sections = ["TEXT EVIDENCE:\n" + "\n\n".join(text_parts)] if text_parts else []
    sections.append("GRAPH EVIDENCE:\n" + "\n\n".join(graph_parts))
    return PackedContext(text="\n\n".join(sections), citations=citations, graph_evidence=selected_graph_evidence)


def _format_text_chunks(chunks: list[RetrievedChunk], *, label_prefix: str) -> list[str]:
    parts: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        content = chunk.content.strip()
        location = _format_location(chunk.page_start, chunk.page_end)
        title = chunk.document_name or chunk.chunk_id
        legal_path = f" — {chunk.legal_path}" if chunk.legal_path else ""
        label = f"[{label_prefix}{index}]" if label_prefix else f"[{index}]"
        parts.append(f"{label} {title}{legal_path}{location}\n{content}".strip())
    return parts


def _format_graph_evidence(evidence: GraphEvidence, index: int) -> str:
    lines = [f"[G{index}] {evidence.subject} --{evidence.predicate}--> {evidence.object}"]
    if evidence.evidence_text.strip():
        lines.append(f"Evidence: {evidence.evidence_text.strip()}")
    if evidence.source_chunk_ids:
        lines.append(f"Source chunks: {', '.join(evidence.source_chunk_ids)}")
    return "\n".join(lines)


def _format_location(page_start: int | None, page_end: int | None) -> str:
    if page_start is None:
        return ""
    if page_end is None or page_end == page_start:
        return f" (trang {page_start})"
    return f" (trang {page_start}-{page_end})"

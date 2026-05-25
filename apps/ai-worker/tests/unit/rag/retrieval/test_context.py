from __future__ import annotations

from src.rag.retrieval.context import build_context
from src.rag.retrieval.models import GraphEvidence, RetrievedChunk


def test_build_context_keeps_configured_chunks_and_citations() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="chunk-1",
            content="A" * 20,
            score=0.9,
            source="rerank",
            document_name="Doc 1",
            legal_path="Mục 1",
            page_start=1,
            page_end=2,
        ),
        RetrievedChunk(
            chunk_id="chunk-2",
            content="B" * 20,
            score=0.8,
            source="rerank",
            document_name="Doc 2",
            legal_path="Mục 2",
            page_start=3,
            page_end=3,
        ),
    ]

    packed = build_context(chunks, max_chunks=2)

    assert "[1] Doc 1" in packed.text
    assert len(packed.citations) == 2
    assert packed.citations[0].chunk_id == "chunk-1"
    assert packed.citations[1].page_start == 3


def test_build_context_formats_text_and_graph_evidence_sections() -> None:
    chunks = [
        RetrievedChunk(
            chunk_id="chunk-1",
            content="Sinh viên cần nộp minh chứng hợp lệ.",
            score=0.9,
            source="rerank",
            document_name="Quy trình hồ sơ",
            legal_path="Mục 1",
            page_start=4,
        ),
    ]
    graph_evidence = [
        GraphEvidence(
            evidence_id="rel-1",
            subject="Hồ sơ sinh viên",
            predicate="REQUIRES",
            object="Minh chứng hợp lệ",
            relation_type="REQUIRES",
            score=0.8,
            evidence_text="Hồ sơ cần minh chứng hợp lệ để được xử lý.",
            source_chunk_ids=("chunk-1", "chunk-2"),
        ),
        GraphEvidence(
            evidence_id="rel-2",
            subject="Cán bộ phòng đào tạo",
            predicate="RESPONSIBLE_FOR",
            object="Duyệt hồ sơ sinh viên",
            relation_type="RESPONSIBLE_FOR",
            score=0.7,
        ),
    ]

    packed = build_context(chunks, max_chunks=1, graph_evidence=graph_evidence)

    assert "TEXT EVIDENCE:" in packed.text
    assert "GRAPH EVIDENCE:" in packed.text
    assert "[T1] Quy trình hồ sơ — Mục 1 (trang 4)" in packed.text
    assert "[G1] Hồ sơ sinh viên --REQUIRES--> Minh chứng hợp lệ" in packed.text
    assert "Evidence: Hồ sơ cần minh chứng hợp lệ để được xử lý." in packed.text
    assert "Source chunks: chunk-1, chunk-2" in packed.text
    assert "[G2] Cán bộ phòng đào tạo --RESPONSIBLE_FOR--> Duyệt hồ sơ sinh viên" in packed.text
    assert packed.graph_evidence == tuple(graph_evidence)


def test_build_context_keeps_text_only_format_when_graph_evidence_empty() -> None:
    chunks = [RetrievedChunk(chunk_id="chunk-1", content="Nội dung", score=0.9, source="rerank", document_name="Doc")]

    packed = build_context(chunks, max_chunks=1, graph_evidence=[])

    assert "[1] Doc" in packed.text
    assert "TEXT EVIDENCE:" not in packed.text
    assert "GRAPH EVIDENCE:" not in packed.text
    assert packed.graph_evidence == ()

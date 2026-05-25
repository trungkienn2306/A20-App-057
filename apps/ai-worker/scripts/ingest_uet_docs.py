from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

AI_WORKER_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_WORKER_DIR))

from src.rag.config import RagSettings
from src.rag.ingestion.chunker import build_canonical_kg_from_markdown, load_markdown
from src.rag.ingestion.report import build_ingest_report
from src.rag.kg.embeddings import (
    IngestEmbeddingMetrics,
    build_ingest_embeddings,
    embed_chunk_vectors,
)
from src.rag.kg.extractor import extract_knowledge_graph
from src.rag.kg.metadata_enricher import enrich_metadata
from src.rag.kg.neo4j_constraints import setup_indexes
from src.rag.kg.neo4j_queries import validate_document_counts
from src.rag.kg.neo4j_writer import Neo4jWriter
from src.rag.llm.client import IngestLlmMetrics, TrackedLlmClient, build_ingest_llm


def open_neo4j_driver(settings: RagSettings) -> Any:
    from neo4j import GraphDatabase

    return GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )


VALIDATED_FIRST_FILE = Path(
    "data/UET_DOC/datalab-output-Quy dinh khen thuong tai Truong DHCN 2023.pdf.md"
)
LEGACY_FILE_FALLBACKS = {
    VALIDATED_FIRST_FILE: Path(
        "data/UET_DOC/Quy dinh khen thuong tai Truong DHCN 2023.pdf.md"
    ),
    Path(
        "data/UET_DOC/"
        "datalab-output-Quy-che-32-ngay-05-1-2017-Quy-che-Cong-tac-sinh-vien-"
        "tai-Dai-hoc-Quoc-gia-Ha-Noi.pdf.md"
    ): Path("data/UET_DOC/Cong-tac-sinh-vien-tai-Dai-hoc-Quoc-gia-Ha-Noi.pdf.md"),
    Path("data/UET_DOC/datalab-output-Quy-chế-ĐTĐH-3626.pdf.md"): Path(
        "data/UET_DOC/Quy-chế-ĐTĐH-3626.pdf.md"
    ),
    Path(
        "data/UET_DOC/"
        "datalab-output-Signed.Dieu chinh quy dinh khen thuong 2025.pdf.md"
    ): Path("data/UET_DOC/Dieu chinh quy dinh khen thuong 2025.pdf.md"),
}
UET_DOC_FILES = tuple(LEGACY_FILE_FALLBACKS)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest UET markdown docs into canonical KG stores."
    )
    parser.add_argument(
        "--file",
        type=Path,
        help="Relative or absolute markdown file to ingest.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Process all planned UET markdown docs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build report without writing to external stores.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Build and print validation report only.",
    )
    parser.add_argument(
        "--setup-indexes",
        action="store_true",
        help="Create Neo4j constraints and indexes only.",
    )
    parser.add_argument(
        "--skip-validated-first",
        action="store_true",
        help="Skip the first validated UET document during --all.",
    )
    parser.add_argument(
        "--with-llm",
        action="store_true",
        help="Run LLM metadata enrichment and entity/relation extraction.",
    )
    return parser.parse_args()


def main() -> None:
    asyncio.run(_main())


async def _main() -> None:
    args = parse_args()
    settings = RagSettings()

    if args.setup_indexes:
        with open_neo4j_driver(settings) as driver:
            setup_indexes(driver, settings.embedding_dimension)
        return

    files = _resolve_files(args)
    reports: list[dict[str, Any]] = []
    run_started_at = time.perf_counter()
    for file_path in files:
        total_started_at = time.perf_counter()
        source_path = (
            file_path.relative_to(AI_WORKER_DIR)
            if file_path.is_relative_to(AI_WORKER_DIR)
            else file_path
        )
        phase_latency_ms: dict[str, float] = {}
        phase_status: dict[str, str] = {}
        llm_metrics = IngestLlmMetrics(
            input_cost_per_1m_tokens=settings.ingest_input_cost_per_1m_tokens,
            output_cost_per_1m_tokens=settings.ingest_output_cost_per_1m_tokens,
        )
        embedding_metrics = IngestEmbeddingMetrics()
        active_phase = "load_markdown"
        report: dict[str, Any]

        try:
            load_started_at = time.perf_counter()
            markdown = load_markdown(file_path, settings.max_ingest_file_bytes)
            phase_latency_ms["load_markdown"] = _elapsed_ms(load_started_at)
            phase_status["load_markdown"] = "success"

            active_phase = "chunking"
            chunk_started_at = time.perf_counter()
            kg = build_canonical_kg_from_markdown(
                markdown,
                document_name=file_path.name,
                source_path=str(source_path),
            )
            phase_latency_ms["chunking"] = _elapsed_ms(chunk_started_at)
            phase_status["chunking"] = "success"

            if args.with_llm:
                llm = build_ingest_llm(settings)

                active_phase = "metadata_enrichment"
                metadata_started_at = time.perf_counter()
                kg = await enrich_metadata(
                    kg,
                    TrackedLlmClient(llm, llm_metrics, phase="metadata_enrichment"),
                )
                phase_latency_ms["metadata_enrichment"] = _elapsed_ms(metadata_started_at)
                phase_status["metadata_enrichment"] = "success"

                active_phase = "kg_extraction"
                extraction_started_at = time.perf_counter()
                kg = await extract_knowledge_graph(
                    kg,
                    TrackedLlmClient(llm, llm_metrics, phase="kg_extraction"),
                )
                phase_latency_ms["kg_extraction"] = _elapsed_ms(extraction_started_at)
                phase_status["kg_extraction"] = "success"

                active_phase = "chunk_embedding"
                embedding_started_at = time.perf_counter()
                kg = await embed_chunk_vectors(
                    kg,
                    build_ingest_embeddings(settings),
                    settings.embedding_dimension,
                    settings.embedding_batch_size,
                    metrics=embedding_metrics,
                )
                phase_latency_ms["chunk_embedding"] = _elapsed_ms(embedding_started_at)
                phase_status["chunk_embedding"] = "success"

            report = build_ingest_report(kg)
            report["status"] = "success"
            report["failed_phase"] = None
            report["error"] = None
            report["latency_ms"] = phase_latency_ms
            report["phase_status"] = phase_status
            report["llm_usage"] = llm_metrics.to_report()
            report["embedding_usage"] = (
                embedding_metrics.to_report(settings.embedding_input_cost_per_1m_tokens)
                if args.with_llm
                else None
            )

            if args.validate_only:
                active_phase = "validate_neo4j"
                with open_neo4j_driver(settings) as driver:
                    neo4j_counts = validate_document_counts(driver, kg.document.doc_id)
                phase_status["validate_neo4j"] = "success"
                report["neo4j"] = neo4j_counts
                base_validated = (
                    neo4j_counts["documents"] == 1
                    and neo4j_counts["chunks"] == len(kg.chunks)
                    and neo4j_counts["tables"] == sum(chunk.is_table for chunk in kg.chunks)
                )
                llm_validated = (
                    neo4j_counts["entities"] == len(kg.entities)
                    and neo4j_counts["relations"] == len(kg.relations)
                    if args.with_llm
                    else True
                )
                report["validated"] = base_validated and llm_validated
                report["graph_enriched"] = (
                    neo4j_counts["entities"] > 0 and neo4j_counts["relations"] > 0
                )
            elif not args.dry_run:
                active_phase = "neo4j_write"
                write_started_at = time.perf_counter()
                with open_neo4j_driver(settings) as driver:
                    Neo4jWriter(driver).write(kg)
                phase_latency_ms["neo4j_write"] = _elapsed_ms(write_started_at)
                phase_status["neo4j_write"] = "success"

        except Exception as exc:
            phase_status[active_phase] = "failed"
            report = {
                "document": file_path.name,
                "source_path": str(source_path),
                "status": "failed",
                "failed_phase": active_phase,
                "error": {
                    "type": type(exc).__name__,
                    "message": str(exc),
                },
                "latency_ms": phase_latency_ms,
                "phase_status": phase_status,
                "llm_usage": llm_metrics.to_report(),
                "embedding_usage": (
                    embedding_metrics.to_report(settings.embedding_input_cost_per_1m_tokens)
                    if args.with_llm
                    else None
                ),
            }

        report["total_latency_ms"] = _elapsed_ms(total_started_at)
        reports.append(report)

    run_observability = _build_run_observability(reports, _elapsed_ms(run_started_at))
    print(
        json.dumps(
            {"reports": reports, "run_observability": run_observability},
            ensure_ascii=False,
            indent=2,
        )
    )
    if run_observability["documents_failed"] > 0:
        raise SystemExit(1)


def _elapsed_ms(started_at: float) -> float:
    return round((time.perf_counter() - started_at) * 1000, 2)


def _build_run_observability(
    reports: list[dict[str, Any]],
    total_run_latency_ms: float,
) -> dict[str, Any]:
    documents_total = len(reports)
    documents_failed = sum(1 for report in reports if report.get("status") == "failed")
    documents_succeeded = documents_total - documents_failed
    phase_failures: dict[str, int] = {}
    total_chunks = 0
    for report in reports:
        total_chunks += int(report.get("chunks") or 0)
        failed_phase = report.get("failed_phase")
        if isinstance(failed_phase, str) and failed_phase:
            phase_failures[failed_phase] = phase_failures.get(failed_phase, 0) + 1
    docs_per_min = (documents_succeeded * 60_000 / total_run_latency_ms) if total_run_latency_ms else 0.0
    chunks_per_min = (total_chunks * 60_000 / total_run_latency_ms) if total_run_latency_ms else 0.0
    return {
        "documents_total": documents_total,
        "documents_succeeded": documents_succeeded,
        "documents_failed": documents_failed,
        "error_rate": round(documents_failed / documents_total, 6) if documents_total else 0.0,
        "phase_failures": phase_failures,
        "throughput": {
            "docs_per_min": round(docs_per_min, 2),
            "chunks_per_min": round(chunks_per_min, 2),
        },
        "total_run_latency_ms": total_run_latency_ms,
    }


def _resolve_files(args: argparse.Namespace) -> list[Path]:
    if args.file and args.all:
        raise SystemExit("Use either --file or --all, not both.")
    if args.file:
        return [_resolve_path(args.file)]
    if args.all:
        files = UET_DOC_FILES[1:] if args.skip_validated_first else UET_DOC_FILES
        return [_resolve_path(path) for path in files]
    raise SystemExit("Provide --file, --all, or --setup-indexes.")


def _resolve_path(path: Path) -> Path:
    allowed_root = (AI_WORKER_DIR / "data" / "UET_DOC").resolve()
    resolved = path.resolve() if path.is_absolute() else (AI_WORKER_DIR / path).resolve()
    if resolved.exists():
        return _validate_ingest_path(resolved, allowed_root)

    fallback = _legacy_fallback_for(path, resolved)
    if fallback is not None:
        fallback_resolved = (
            fallback.resolve()
            if fallback.is_absolute()
            else (AI_WORKER_DIR / fallback).resolve()
        )
        if fallback_resolved.exists():
            return _validate_ingest_path(fallback_resolved, allowed_root)

    raise SystemExit(f"File not found: {resolved}")


def _legacy_fallback_for(path: Path, resolved: Path) -> Path | None:
    candidate_paths = [path]
    try:
        candidate_paths.append(resolved.relative_to(AI_WORKER_DIR.resolve()))
    except ValueError:
        pass
    candidate_keys = {_path_key(candidate) for candidate in candidate_paths}
    for legacy_path, fallback_path in LEGACY_FILE_FALLBACKS.items():
        if _path_key(legacy_path) in candidate_keys:
            return fallback_path
    return None


def _path_key(path: Path) -> str:
    return path.as_posix().lower()


def _validate_ingest_path(path: Path, allowed_root: Path) -> Path:
    if path.suffix.lower() != ".md":
        raise SystemExit(f"Only markdown files can be ingested: {path}")
    try:
        path.relative_to(allowed_root)
    except ValueError as exc:
        raise SystemExit(f"File must be under {allowed_root}: {path}") from exc
    return path


if __name__ == "__main__":
    main()

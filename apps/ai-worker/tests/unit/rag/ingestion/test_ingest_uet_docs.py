from __future__ import annotations

import importlib.util
import pytest
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parents[4] / "scripts" / "ingest_uet_docs.py"


def _load_script_module():
    spec = importlib.util.spec_from_file_location("ingest_uet_docs_test_module", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load ingest_uet_docs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_resolve_path_applies_legacy_fallback_for_absolute_input(tmp_path, monkeypatch) -> None:
    module = _load_script_module()
    legacy_path = Path("data/UET_DOC/old.md")
    fallback_path = Path("data/UET_DOC/current.md")
    current_file = tmp_path / fallback_path
    current_file.parent.mkdir(parents=True)
    current_file.write_text("content", encoding="utf-8")

    monkeypatch.setattr(module, "AI_WORKER_DIR", tmp_path)
    monkeypatch.setattr(module, "LEGACY_FILE_FALLBACKS", {legacy_path: fallback_path})

    resolved = module._resolve_path(tmp_path / legacy_path)

    assert resolved == current_file.resolve()


def test_build_run_observability_aggregates_failure_rate_and_throughput() -> None:
    module = _load_script_module()

    observability = module._build_run_observability(
        reports=[
            {
                "status": "success",
                "chunks": 10,
                "failed_phase": None,
            },
            {
                "status": "failed",
                "chunks": 3,
                "failed_phase": "chunk_embedding",
            },
        ],
        total_run_latency_ms=60000,
    )

    assert observability["documents_total"] == 2
    assert observability["documents_succeeded"] == 1
    assert observability["documents_failed"] == 1
    assert observability["error_rate"] == 0.5
    assert observability["phase_failures"] == {"chunk_embedding": 1}
    assert observability["throughput"]["docs_per_min"] == pytest.approx(1.0)
    assert observability["throughput"]["chunks_per_min"] == pytest.approx(13.0)

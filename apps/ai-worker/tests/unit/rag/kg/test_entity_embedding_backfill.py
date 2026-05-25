from __future__ import annotations

from scripts.backfill_entity_embeddings import _dry_run_report, _prepare_embedding_rows


def test_prepare_embedding_rows_skips_missing_entity_ids() -> None:
    rows = [
        {
            "entity": {
                "entity_id": "entity-1",
                "name": "Khen thưởng",
                "description": "Quy định khen thưởng.",
            },
            "relation_contexts": [],
        },
        {"entity": {"name": "Thiếu ID"}, "relation_contexts": []},
    ]

    prepared_rows, skipped_rows = _prepare_embedding_rows(rows)

    assert skipped_rows == 1
    assert [row["entity_id"] for row in prepared_rows] == ["entity-1"]
    assert "Name: Khen thưởng" in prepared_rows[0]["embedding_text"]


def test_dry_run_report_includes_skipped_rows_and_samples() -> None:
    report = _dry_run_report(
        [
            {
                "entity_id": "entity-1",
                "name": "Khen thưởng",
                "embedding_text": "Name: Khen thưởng",
            }
        ],
        force=True,
        skipped_rows=2,
    )

    assert report["dry_run"] is True
    assert report["force"] is True
    assert report["selected_entities"] == 1
    assert report["skipped_rows"] == 2
    assert report["samples"][0]["embedding_text_chars"] == len("Name: Khen thưởng")

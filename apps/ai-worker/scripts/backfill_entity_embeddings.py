from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AI_WORKER_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_WORKER_DIR))

from src.rag.config import RagSettings
from src.rag.kg.embeddings import (
    IngestEmbeddingMetrics,
    build_entity_embedding_text,
    build_ingest_embeddings,
    embed_text_vectors,
)
from src.rag.kg.neo4j_constraints import setup_indexes


DEFAULT_RELATION_CONTEXT_LIMIT = 5
MAX_BATCH_SIZE = 128
MAX_LIMIT = 100_000


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backfill Neo4j Entity embeddings from existing graph data.")
    parser.add_argument("--batch-size", type=int, help="Embedding batch size. Defaults to EMBEDDING_BATCH_SIZE.")
    parser.add_argument("--limit", type=int, help="Maximum number of entities to process.")
    parser.add_argument("--force", action="store_true", help="Rebuild embeddings for entities that already have one.")
    parser.add_argument("--dry-run", action="store_true", help="Report selected entities without embedding or writing.")
    return parser.parse_args()


def open_neo4j_driver(settings: RagSettings) -> Any:
    from neo4j import GraphDatabase

    return GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )


def main() -> None:
    asyncio.run(_main())


async def _main() -> None:
    args = parse_args()
    settings = RagSettings()
    batch_size = args.batch_size or settings.embedding_batch_size
    if batch_size <= 0 or batch_size > MAX_BATCH_SIZE:
        raise SystemExit(f"--batch-size must be between 1 and {MAX_BATCH_SIZE}")
    if args.limit is not None and (args.limit <= 0 or args.limit > MAX_LIMIT):
        raise SystemExit(f"--limit must be between 1 and {MAX_LIMIT}")

    with open_neo4j_driver(settings) as driver:
        setup_indexes(driver, settings.embedding_dimension)
        if args.dry_run:
            rows = _fetch_entity_rows(
                driver,
                force=args.force,
                limit=args.limit or batch_size,
                relation_limit=DEFAULT_RELATION_CONTEXT_LIMIT,
                after_entity_id="",
            )
            prepared_rows, skipped_rows = _prepare_embedding_rows(rows)
            _print_report(_dry_run_report(prepared_rows, args.force, skipped_rows))
            return

        metrics = IngestEmbeddingMetrics()
        embeddings = build_ingest_embeddings(settings)
        selected_entities = 0
        embedded_entities = 0
        skipped_rows = 0
        after_entity_id = ""
        remaining = args.limit or MAX_LIMIT
        while remaining > 0:
            page_limit = min(batch_size, remaining)
            rows = _fetch_entity_rows(
                driver,
                force=args.force,
                limit=page_limit,
                relation_limit=DEFAULT_RELATION_CONTEXT_LIMIT,
                after_entity_id=after_entity_id,
            )
            if not rows:
                break
            after_entity_id = _last_entity_id(rows)
            prepared_rows, skipped_count = _prepare_embedding_rows(rows)
            selected_entities += len(prepared_rows)
            skipped_rows += skipped_count
            remaining -= len(rows)
            if not prepared_rows:
                continue
            texts = [row["embedding_text"] for row in prepared_rows]
            vectors = await embed_text_vectors(
                texts,
                embeddings,
                settings.embedding_dimension,
                batch_size=batch_size,
                metrics=metrics,
            )
            write_rows = [
                {
                    "entity_id": row["entity_id"],
                    "embedding_text": row["embedding_text"],
                    "embedding": list(vector),
                }
                for row, vector in zip(prepared_rows, vectors)
            ]
            _write_embeddings(driver, write_rows, settings)
            embedded_entities += len(write_rows)
        _print_report(
            {
                "status": "success",
                "dry_run": False,
                "force": args.force,
                "selected_entities": selected_entities,
                "embedded_entities": embedded_entities,
                "skipped_rows": skipped_rows,
                "embedding_usage": metrics.to_report(settings.embedding_input_cost_per_1m_tokens),
            }
        )


def _fetch_entity_rows(
    driver: Any,
    *,
    force: bool,
    limit: int,
    relation_limit: int,
    after_entity_id: str,
) -> list[dict[str, Any]]:
    query = """
    MATCH (entity:Entity)
    WHERE ($force OR entity.embedding IS NULL)
      AND entity.entity_id > $after_entity_id
    WITH entity
    ORDER BY entity.entity_id
    LIMIT $limit
    CALL (entity) {
        OPTIONAL MATCH (entity)-[relation]-(other:Entity)
        WITH relation
        WHERE relation IS NOT NULL
        ORDER BY coalesce(relation.confidence, 1.0) * coalesce(relation.weight, 1.0) DESC
        LIMIT $relation_limit
        RETURN collect({
            relation_type: type(relation),
            description: relation.description,
            keywords: relation.keywords,
            evidence_text: relation.evidence_text
        }) AS relation_contexts
    }
    RETURN entity {
        .entity_id,
        .name,
        .normalized_name,
        .entity_type,
        .aliases,
        .description
    } AS entity,
    relation_contexts
    """
    with driver.session() as session:
        return session.run(
            query,
            force=force,
            limit=limit,
            relation_limit=relation_limit,
            after_entity_id=after_entity_id,
        ).data()


def _last_entity_id(rows: list[dict[str, Any]]) -> str:
    entity = (rows[-1].get("entity") or {}) if rows else {}
    return str(entity.get("entity_id") or "")


def _prepare_embedding_rows(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    prepared_rows = [_prepare_embedding_row(row) for row in rows]
    valid_rows = [row for row in prepared_rows if row["entity_id"]]
    return valid_rows, len(prepared_rows) - len(valid_rows)


def _prepare_embedding_row(row: dict[str, Any]) -> dict[str, Any]:
    entity = row.get("entity") or {}
    relation_contexts = row.get("relation_contexts") or []
    entity_id = str(entity.get("entity_id") or "")
    return {
        "entity_id": entity_id,
        "name": str(entity.get("name") or ""),
        "embedding_text": build_entity_embedding_text(entity, relation_contexts),
    }


def _write_embeddings(driver: Any, rows: list[dict[str, Any]], settings: RagSettings) -> None:
    if not rows:
        return
    query = """
    UNWIND $rows AS row
    MATCH (entity:Entity {entity_id: row.entity_id})
    SET entity.embedding_text = row.embedding_text,
        entity.embedding = row.embedding,
        entity.embedding_model = $embedding_model,
        entity.embedding_dimension = $embedding_dimension,
        entity.embedding_indexed_at = $embedding_indexed_at
    """
    with driver.session() as session:
        session.run(
            query,
            rows=rows,
            embedding_model=settings.embedding_model,
            embedding_dimension=settings.embedding_dimension,
            embedding_indexed_at=datetime.now(timezone.utc).isoformat(),
        )


def _dry_run_report(rows: list[dict[str, Any]], force: bool, skipped_rows: int) -> dict[str, Any]:
    samples = [
        {
            "entity_id": row["entity_id"],
            "name": row["name"],
            "embedding_text_chars": len(row["embedding_text"]),
        }
        for row in rows[:10]
    ]
    return {
        "status": "success",
        "dry_run": True,
        "force": force,
        "selected_entities": len(rows),
        "skipped_rows": skipped_rows,
        "samples": samples,
    }


def _print_report(report: dict[str, Any]) -> None:
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

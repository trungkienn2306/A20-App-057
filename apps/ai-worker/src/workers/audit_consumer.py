"""Persist chatbot Redis Stream audit events into PostgreSQL."""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import logging
from collections.abc import Iterable
from datetime import datetime
from typing import Any
from uuid import UUID

from redis.exceptions import ResponseError
from sqlalchemy import text

from src.core.audit_log import (
    AUDIT_CONSUMER_GROUP,
    AUDIT_DEADLETTER_STREAM_KEY,
    AUDIT_STREAM_KEY,
    validate_audit_event,
)
from src.core.db import get_write_session_factory
from src.core.redis import close_redis, get_redis

logger = logging.getLogger(__name__)

DEFAULT_BATCH_SIZE = 50
DEFAULT_BLOCK_MS = 5000
DEFAULT_STALE_IDLE_MS = 60000
_MAX_DEADLETTER_FIELD_LENGTH = 500
_MAX_DEADLETTER_FIELDS = 30

_INSERT_AUDIT_SQL = text(
    """
    INSERT INTO chat_audit_logs (
        event_id,
        session_id,
        user_id,
        role,
        locale,
        raw_question,
        intent,
        generated_sql,
        sql_validated,
        sql_error,
        retry_count,
        query_row_count,
        answer,
        langfuse_trace_id,
        latency_ms,
        tokens_input,
        tokens_output,
        created_at,
        metadata_json
    ) VALUES (
        CAST(:event_id AS uuid),
        CAST(:session_id AS uuid),
        CAST(:user_id AS uuid),
        :role,
        :locale,
        :raw_question,
        :intent,
        NULL,
        :sql_validated,
        :sql_error,
        0,
        NULL,
        :answer,
        :langfuse_trace_id,
        :latency_ms,
        NULL,
        NULL,
        CAST(:created_at AS timestamp with time zone),
        CAST(:metadata_json AS jsonb)
    )
    ON CONFLICT (event_id) WHERE event_id IS NOT NULL DO NOTHING
    """
)


def _success_value(value: Any) -> bool:
    return str(value).lower() == "true"


def _validate_uuid(value: Any) -> str:
    return str(UUID(str(value)))


def _validate_created_at(value: Any) -> datetime:
    text_value = str(value)
    return datetime.fromisoformat(text_value.replace("Z", "+00:00"))


def _validate_latency_ms(value: Any) -> int:
    return max(0, int(value or 0))


def _metadata_json(fields: dict[str, Any]) -> str:
    value = fields.get("metadata_json")
    if not value:
        return "{}"
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return "{}"
        if isinstance(parsed, dict):
            return json.dumps(parsed, ensure_ascii=False, sort_keys=True)
    return "{}"


def map_event_to_row(fields: dict[str, Any]) -> dict[str, Any]:
    event_type = str(fields.get("event_type", "unknown"))[:100]
    success = _success_value(fields.get("success"))
    return {
        "event_id": _validate_uuid(fields["event_id"]),
        "session_id": _validate_uuid(fields["session_id"]),
        "user_id": _validate_uuid(fields["user_id"]),
        "role": str(fields["role"])[:20],
        "locale": "vi",
        "raw_question": f"[redacted:{event_type}]",
        "intent": str(fields.get("intent") or "unknown")[:30],
        "sql_validated": success,
        "sql_error": None if success else str(fields.get("error_code") or event_type)[:500],
        "answer": event_type,
        "langfuse_trace_id": fields.get("langfuse_trace_id"),
        "latency_ms": _validate_latency_ms(fields.get("latency_ms")),
        "created_at": _validate_created_at(fields["created_at"]),
        "metadata_json": _metadata_json(fields),
    }


async def ensure_consumer_group(
    *,
    stream_key: str = AUDIT_STREAM_KEY,
    group_name: str = AUDIT_CONSUMER_GROUP,
) -> None:
    redis = get_redis()
    try:
        await redis.xgroup_create(stream_key, group_name, id="$", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def _deadletter_and_ack(
    message_id: str,
    fields: dict[str, Any],
    reason: str,
    *,
    stream_key: str,
    group_name: str,
) -> None:
    redis = get_redis()
    deadletter = {
        str(key)[:100]: str(value)[:_MAX_DEADLETTER_FIELD_LENGTH]
        for key, value in list(fields.items())[:_MAX_DEADLETTER_FIELDS]
    }
    deadletter["deadletter_reason"] = reason[:200]
    deadletter["source_message_id"] = message_id
    await redis.xadd(AUDIT_DEADLETTER_STREAM_KEY, deadletter)
    await redis.xack(stream_key, group_name, message_id)


async def process_audit_entry(
    message_id: str,
    fields: dict[str, Any],
    *,
    stream_key: str = AUDIT_STREAM_KEY,
    group_name: str = AUDIT_CONSUMER_GROUP,
) -> bool:
    missing = validate_audit_event(fields)
    if missing:
        await _deadletter_and_ack(
            message_id,
            fields,
            f"missing required fields: {','.join(missing)}",
            stream_key=stream_key,
            group_name=group_name,
        )
        return False

    try:
        row = map_event_to_row(fields)
    except (TypeError, ValueError) as exc:
        await _deadletter_and_ack(
            message_id,
            fields,
            f"invalid event field: {exc}",
            stream_key=stream_key,
            group_name=group_name,
        )
        return False

    async with get_write_session_factory()() as session:
        async with session.begin():
            await session.execute(_INSERT_AUDIT_SQL, row)
    await get_redis().xack(stream_key, group_name, message_id)
    return True


async def process_entries(
    entries: Iterable[tuple[str, dict[str, Any]]],
    *,
    stream_key: str = AUDIT_STREAM_KEY,
    group_name: str = AUDIT_CONSUMER_GROUP,
) -> int:
    processed = 0
    for message_id, fields in entries:
        try:
            if await process_audit_entry(
                message_id,
                fields,
                stream_key=stream_key,
                group_name=group_name,
            ):
                processed += 1
        except Exception as exc:  # noqa: BLE001
            logger.exception("failed to process audit stream entry id=%s", message_id)
            try:
                await _deadletter_and_ack(
                    message_id,
                    fields,
                    f"processing_error:{type(exc).__name__}",
                    stream_key=stream_key,
                    group_name=group_name,
                )
            except Exception:  # noqa: BLE001
                logger.exception("failed to dead-letter audit stream entry id=%s", message_id)
    return processed


async def read_new_events(
    *,
    consumer_name: str,
    stream_key: str = AUDIT_STREAM_KEY,
    group_name: str = AUDIT_CONSUMER_GROUP,
    count: int = DEFAULT_BATCH_SIZE,
    block_ms: int = DEFAULT_BLOCK_MS,
) -> int:
    redis = get_redis()
    result = await redis.xreadgroup(
        group_name,
        consumer_name,
        {stream_key: ">"},
        count=count,
        block=block_ms,
    )
    processed = 0
    for _stream, messages in result or []:
        processed += await process_entries(
            messages,
            stream_key=stream_key,
            group_name=group_name,
        )
    return processed


async def reclaim_stale_events(
    *,
    consumer_name: str,
    stream_key: str = AUDIT_STREAM_KEY,
    group_name: str = AUDIT_CONSUMER_GROUP,
    min_idle_ms: int = DEFAULT_STALE_IDLE_MS,
    count: int = DEFAULT_BATCH_SIZE,
) -> int:
    redis = get_redis()
    try:
        _next_id, messages, _deleted = await redis.xautoclaim(
            stream_key,
            group_name,
            consumer_name,
            min_idle_ms,
            start_id="0-0",
            count=count,
        )
    except AttributeError:
        return 0
    return await process_entries(messages, stream_key=stream_key, group_name=group_name)


async def run_consumer(consumer_name: str) -> None:
    await ensure_consumer_group()
    while True:
        await reclaim_stale_events(consumer_name=consumer_name)
        await read_new_events(consumer_name=consumer_name)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run chatbot audit Redis Stream consumer")
    parser.add_argument("--consumer", default="worker-1")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(run_consumer(args.consumer))
    finally:
        with contextlib.suppress(Exception):
            asyncio.run(close_redis())


if __name__ == "__main__":
    main()

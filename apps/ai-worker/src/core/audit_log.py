"""Redis Stream producer for chatbot audit events."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from src.core.redis import get_redis

logger = logging.getLogger(__name__)

AUDIT_STREAM_KEY = "chat:audit:events"
AUDIT_DEADLETTER_STREAM_KEY = "chat:audit:deadletter"
AUDIT_CONSUMER_GROUP = "audit-db-writers"

_REQUIRED_FIELDS = {
    "event_id",
    "event_type",
    "agent_type",
    "session_id",
    "user_id",
    "role",
    "intent",
    "created_at",
    "success",
    "latency_ms",
}
_ALLOWED_METADATA_KEYS = {
    "approved",
    "block_type",
    "channel",
    "error_code",
    "form_result",
    "is_write_action",
    "requires_form",
    "target_entity_id",
    "target_entity_type",
    "tool_name",
}
_ALLOWED_OPTIONAL_FIELDS = {
    "tool_name",
    "target_entity_type",
    "target_entity_id",
    "langfuse_trace_id",
    "error_code",
}


def _stringify_bool(value: bool) -> str:
    return "true" if value else "false"


def _sanitize_metadata(metadata: dict[str, Any] | None) -> str:
    if not metadata:
        return "{}"
    sanitized: dict[str, str] = {}
    for key, value in metadata.items():
        if key not in _ALLOWED_METADATA_KEYS or value is None:
            continue
        text_value = str(value)
        sanitized[key] = text_value[:200]
    return json.dumps(sanitized, ensure_ascii=False, sort_keys=True)


def build_audit_event(
    *,
    event_type: str,
    agent_type: str,
    session_id: str,
    user_id: str,
    role: str,
    intent: str,
    success: bool,
    latency_ms: int = 0,
    metadata: dict[str, Any] | None = None,
    **optional_fields: Any,
) -> dict[str, str]:
    event = {
        "event_id": str(uuid4()),
        "event_type": event_type,
        "agent_type": agent_type,
        "session_id": str(session_id),
        "user_id": str(user_id),
        "role": str(role),
        "intent": str(intent or "unknown"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "success": _stringify_bool(success),
        "latency_ms": str(max(0, int(latency_ms))),
        "metadata_json": _sanitize_metadata(metadata),
    }
    for key, value in optional_fields.items():
        if key in _ALLOWED_OPTIONAL_FIELDS and value is not None:
            event[key] = str(value)[:200]
    return event


async def emit_audit_event(
    *,
    event_type: str,
    agent_type: str,
    session_id: str,
    user_id: str,
    role: str,
    intent: str,
    success: bool,
    latency_ms: int = 0,
    metadata: dict[str, Any] | None = None,
    stream_key: str = AUDIT_STREAM_KEY,
    **optional_fields: Any,
) -> bool:
    event = build_audit_event(
        event_type=event_type,
        agent_type=agent_type,
        session_id=session_id,
        user_id=user_id,
        role=role,
        intent=intent,
        success=success,
        latency_ms=latency_ms,
        metadata=metadata,
        **optional_fields,
    )
    try:
        await get_redis().xadd(stream_key, event)
    except Exception:  # noqa: BLE001
        logger.exception(
            "failed to enqueue chatbot audit event type=%s session=%s user=%s",
            event_type,
            session_id,
            user_id,
        )
        return False
    return True


def validate_audit_event(fields: dict[str, Any]) -> list[str]:
    missing = sorted(field for field in _REQUIRED_FIELDS if not fields.get(field))
    if missing:
        return missing
    return []

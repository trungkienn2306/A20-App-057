"""Queue service — publishes document processing jobs to Redis."""
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import redis.asyncio as aioredis

from app.core.config import get_settings

DOCUMENT_QUEUE_NAME = "ai_worker:document_processing"


class QueueError(Exception):
    """Raised when a job cannot be enqueued.

    Callers must handle this to avoid leaving documents orphaned in PENDING_AI.
    """


@dataclass
class DocumentJobPayload:
    """Agreed job contract between Upload API and AI Worker (Dev 3).

    Fields: document_id, file_url, student_id, uploaded_by, doc_type_id (optional).
    All UUID fields are serialized as strings.
    """

    document_id: uuid.UUID
    file_url: str
    student_id: uuid.UUID
    uploaded_by: uuid.UUID
    doc_type_id: Optional[uuid.UUID] = None

    def to_dict(self) -> dict:
        return {
            "document_id": str(self.document_id),
            "file_url": self.file_url,
            "student_id": str(self.student_id),
            "uploaded_by": str(self.uploaded_by),
            "doc_type_id": str(self.doc_type_id) if self.doc_type_id else None,
            "enqueued_at": datetime.now(timezone.utc).isoformat(),
        }


async def get_redis_pool() -> aioredis.Redis:
    """Return an async Redis client from the configured URL."""
    settings = get_settings()
    return aioredis.from_url(settings.redis_url, decode_responses=True)


class QueueService:
    """Publishes document jobs to the Redis list consumed by the AI worker."""

    async def enqueue_document_job(self, payload: DocumentJobPayload) -> None:
        """Push a JSON job onto the right-end of the Redis queue.

        Raises:
            QueueError: if Redis is unreachable or the push fails.
        """
        redis = await get_redis_pool()
        try:
            job_json = json.dumps(payload.to_dict())
            await redis.rpush(DOCUMENT_QUEUE_NAME, job_json)
        except Exception as exc:
            raise QueueError(
                f"Failed to enqueue job for document_id={payload.document_id}: {exc}"
            ) from exc
        finally:
            await redis.aclose()

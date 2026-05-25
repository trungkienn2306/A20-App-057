"""Unit tests for queue_service — written BEFORE implementation (TDD Red phase)."""
import json
from dataclasses import asdict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.queue_service import (
    DOCUMENT_QUEUE_NAME,
    DocumentJobPayload,
    QueueError,
    QueueService,
)


# ---------------------------------------------------------------------------
# Payload dataclass
# ---------------------------------------------------------------------------


class TestDocumentJobPayload:
    def test_required_fields_present(self):
        p = DocumentJobPayload(
            document_id=1,
            file_url="http://minio/bucket/doc.pdf",
            student_id=42,
            uploaded_by=42,
        )
        assert p.document_id == 1
        assert p.student_id == 42
        assert p.doc_type_id is None  # optional

    def test_to_dict_contains_all_contract_fields(self):
        p = DocumentJobPayload(
            document_id=5,
            file_url="http://minio/bucket/x.pdf",
            student_id=10,
            uploaded_by=10,
            doc_type_id=3,
        )
        d = p.to_dict()
        assert d["document_id"] == "5"
        assert d["file_url"] == "http://minio/bucket/x.pdf"
        assert d["student_id"] == "10"
        assert d["doc_type_id"] == "3"
        assert d["uploaded_by"] == "10"
        assert "enqueued_at" in d  # timestamp always included

    def test_to_dict_is_json_serialisable(self):
        p = DocumentJobPayload(document_id=1, file_url="u", student_id=1, uploaded_by=1)
        json.dumps(p.to_dict())  # must not raise


# ---------------------------------------------------------------------------
# Enqueue behaviour
# ---------------------------------------------------------------------------


class TestQueueServiceEnqueue:
    def _make_redis(self):
        r = AsyncMock()
        r.rpush = AsyncMock(return_value=1)
        r.aclose = AsyncMock()
        return r

    @pytest.mark.asyncio
    async def test_enqueue_calls_rpush_on_correct_queue(self):
        mock_redis = self._make_redis()

        with patch("app.services.queue_service.get_redis_pool", return_value=mock_redis):
            service = QueueService()
            payload = DocumentJobPayload(
                document_id=7,
                file_url="http://minio/doc7.pdf",
                student_id=3,
                uploaded_by=3,
            )
            await service.enqueue_document_job(payload)

        mock_redis.rpush.assert_called_once()
        call_args = mock_redis.rpush.call_args
        assert call_args[0][0] == DOCUMENT_QUEUE_NAME

    @pytest.mark.asyncio
    async def test_enqueue_publishes_correct_payload_fields(self):
        captured = {}

        async def capture_rpush(queue_name, value):
            captured.update(json.loads(value))

        mock_redis = self._make_redis()
        mock_redis.rpush = AsyncMock(side_effect=capture_rpush)

        with patch("app.services.queue_service.get_redis_pool", return_value=mock_redis):
            service = QueueService()
            await service.enqueue_document_job(
                DocumentJobPayload(
                    document_id=99,
                    file_url="http://minio/doc99.pdf",
                    student_id=5,
                    uploaded_by=5,
                    doc_type_id=2,
                )
            )

        assert captured["document_id"] == "99"
        assert captured["file_url"] == "http://minio/doc99.pdf"
        assert captured["student_id"] == "5"
        assert captured["doc_type_id"] == "2"
        assert captured["uploaded_by"] == "5"
        assert "enqueued_at" in captured

    @pytest.mark.asyncio
    async def test_redis_failure_raises_queue_error_with_document_id(self):
        mock_redis = self._make_redis()
        mock_redis.rpush.side_effect = ConnectionError("Redis down")

        with patch("app.services.queue_service.get_redis_pool", return_value=mock_redis):
            service = QueueService()
            with pytest.raises(QueueError) as exc_info:
                await service.enqueue_document_job(
                    DocumentJobPayload(
                        document_id=42,
                        file_url="http://minio/doc.pdf",
                        student_id=1,
                        uploaded_by=1,
                    )
                )

        assert "42" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_redis_connection_always_closed(self):
        """aclose() must be called even if rpush fails."""
        mock_redis = self._make_redis()
        mock_redis.rpush.side_effect = ConnectionError("Redis down")

        with patch("app.services.queue_service.get_redis_pool", return_value=mock_redis):
            service = QueueService()
            with pytest.raises(QueueError):
                await service.enqueue_document_job(
                    DocumentJobPayload(document_id=1, file_url="u", student_id=1, uploaded_by=1)
                )

        mock_redis.aclose.assert_called_once()

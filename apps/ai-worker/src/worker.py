# -*- coding: utf-8 -*-
"""Celery worker entry point for document verification and sample-processing jobs."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
import multiprocessing as mp
import queue
import tempfile
import time
from collections.abc import Callable
from typing import Any

import boto3
import httpx
from celery import Celery

from src.core.config import get_settings
from src.vision_exceptions import PermanentVisionVerifyError, RetryableVisionVerifyError

_SRC_DIR = os.path.dirname(__file__)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

settings = get_settings()

app = Celery(
    "ai_worker",
    broker=settings.resolved_celery_broker_url,
    backend=settings.resolved_celery_result_backend,
)

app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Ho_Chi_Minh",
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=settings.celery_task_soft_time_limit_seconds,
    task_time_limit=settings.celery_task_time_limit_seconds,
    worker_pool="solo",
)


def _get_pipeline() -> tuple[Any, Any]:
    stages_dir = os.path.join(_SRC_DIR, "vision stages")
    if stages_dir not in sys.path:
        sys.path.insert(0, stages_dir)
    return (
        importlib.import_module("preprocess_markdown_verify"),
        importlib.import_module("preprocess"),
    )


def _s3_client() -> Any:
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region,
    )


def _download_s3(s3_key: str, suffix: str) -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        _s3_client().download_fileobj(settings.s3_bucket_name, s3_key, tmp)
    finally:
        tmp.close()
    return tmp.name


def _patch_backend(path: str, payload: dict[str, Any], *, request_id: str | None = None) -> None:
    headers = {"X-API-Key": settings.backend_internal_api_token}
    if request_id:
        headers["X-Request-ID"] = request_id
    with httpx.Client(timeout=settings.backend_callback_timeout_seconds) as client:
        response = client.patch(
            f"{settings.backend_internal_api_url.rstrip('/')}{path}",
            json=payload,
            headers=headers,
        )
        response.raise_for_status()


def _job_key(job_id: str) -> str:
    return f"ai-worker:job:{job_id}"


def _sample_job_id(doc_type_id: str, file_s3_key: str) -> str:
    digest = hashlib.sha256(f"{doc_type_id}:{file_s3_key}".encode("utf-8")).hexdigest()
    return f"process-sample:{digest}"


def _mark_job_state(job_id: str, state: str, payload: dict[str, Any] | None = None) -> None:
    with app.connection_for_write() as connection:
        client = connection.default_channel.client
        value = json.dumps({"state": state, "payload": payload or {}}, ensure_ascii=False)
        client.set(_job_key(job_id), value, ex=settings.celery_job_state_ttl_seconds)


def _job_completed(job_id: str) -> bool:
    with app.connection_for_read() as connection:
        client = connection.default_channel.client
        raw_value = client.get(_job_key(job_id))
    if not raw_value:
        return False
    value = raw_value.decode("utf-8") if isinstance(raw_value, bytes) else str(raw_value)
    try:
        return json.loads(value).get("state") in {"succeeded", "handled"}
    except json.JSONDecodeError:
        return False



def _job_succeeded(job_id: str) -> bool:
    with app.connection_for_read() as connection:
        client = connection.default_channel.client
        raw_value = client.get(_job_key(job_id))
    if not raw_value:
        return False
    value = raw_value.decode("utf-8") if isinstance(raw_value, bytes) else str(raw_value)
    try:
        return json.loads(value).get("state") == "succeeded"
    except json.JSONDecodeError:
        return False


def _deadletter_job(job_id: str, task_name: str, error: Exception) -> None:
    entry = {
        "job_id": job_id,
        "task_name": task_name,
        "error_type": type(error).__name__,
    }
    error_code = getattr(error, "error_code", None)
    if error_code:
        entry["error_code"] = str(error_code)
    with app.connection_for_write() as connection:
        connection.default_channel.client.rpush(settings.celery_dlq_key, json.dumps(entry))
    _mark_job_state(job_id, "dead-letter", entry)


def _is_permanent_error(error: Exception) -> bool:
    return isinstance(error, PermanentVisionVerifyError)


class _DeadlineExceeded(RetryableVisionVerifyError):
    def __init__(self, timeout_seconds: float) -> None:
        super().__init__(
            f"AI verify vuot qua {timeout_seconds:g} giay",
            error_code="verify_deadline_exceeded",
        )


def _run_pipeline_process(
    output_queue: mp.Queue,
    upload_path: str,
    sample_path: str,
) -> None:
    try:
        pipeline_verify, _ = _get_pipeline()
        output_queue.put(("result", pipeline_verify.run(upload_path, sample_path)))
    except PermanentVisionVerifyError as exc:
        output_queue.put(("permanent_error", exc.error_code))
    except RetryableVisionVerifyError as exc:
        output_queue.put(("retryable_error", exc.error_code))
    except BaseException as exc:  # noqa: BLE001
        output_queue.put(("retryable_error", type(exc).__name__))


def _run_verify_pipeline_with_deadline(
    upload_path: str,
    sample_path: str,
    timeout_seconds: float,
) -> dict[str, Any]:
    output_queue: mp.Queue = mp.Queue(maxsize=1)
    process = mp.Process(
        target=_run_pipeline_process,
        args=(output_queue, upload_path, sample_path),
    )
    process.start()
    process.join(timeout_seconds)
    if process.is_alive():
        process.terminate()
        process.join()
        raise _DeadlineExceeded(timeout_seconds)
    try:
        status, payload = output_queue.get(timeout=1)
    except queue.Empty as exc:
        raise RetryableVisionVerifyError(
            "AI verify process exited without result",
            error_code="verify_process_empty_result",
        ) from exc
    if status == "permanent_error":
        raise PermanentVisionVerifyError(
            "AI verify failed with permanent pipeline error",
            error_code=str(payload),
        )
    if status == "retryable_error":
        raise RetryableVisionVerifyError(
            "AI verify failed with retryable pipeline error",
            error_code=str(payload),
        )
    return payload


def _retry_or_deadletter(
    task: Any,
    job_id: str,
    error: Exception,
    *,
    on_deadletter: Callable[[Exception], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if _is_permanent_error(error) or task.request.retries >= settings.celery_task_max_retries:
        _deadletter_job(job_id, task.name, error)
        if on_deadletter:
            result = on_deadletter(error)
            _mark_job_state(job_id, "handled", result)
            return result
        raise error
    raise task.retry(
        exc=error,
        countdown=settings.celery_task_retry_backoff_seconds * (2**task.request.retries),
    )


def _fallback_document_ai(doc_id: str, job_id: str, reason: str) -> dict[str, Any]:
    _patch_backend(
        f"/api/v1/internal/documents/{doc_id}",
        {
            "ai_error": reason[:500],
            "event_id": job_id,
        },
        request_id=job_id,
    )
    return {"job_id": job_id, "doc_id": doc_id, "status": "FALLBACK_MANUAL_REVIEW", "accepted": False}


def _run_idempotent_job(
    task: Any,
    job_id: str,
    callback: Callable[[], dict[str, Any]],
    *,
    on_deadletter: Callable[[Exception], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if _job_completed(job_id):
        return {"job_id": job_id, "status": "SKIPPED_DUPLICATE"}
    _mark_job_state(job_id, "running")
    try:
        result = callback()
    except Exception as exc:  # noqa: BLE001
        return _retry_or_deadletter(task, job_id, exc, on_deadletter=on_deadletter)
    _mark_job_state(job_id, "succeeded", result)
    return result


@app.task(bind=True, name="ai_worker.verify_document", max_retries=settings.celery_task_max_retries)
def verify_document(self, doc_id: str, file_s3_key: str, sample_file_s3_key: str):
    job_id = f"verify-document:{doc_id}"

    def _execute() -> dict[str, Any]:
        started_at = time.monotonic()
        local_file = None
        local_sample_file = None
        try:
            ext = os.path.splitext(file_s3_key)[1] or ".pdf"
            local_file = _download_s3(file_s3_key, suffix=ext)
            sample_ext = os.path.splitext(sample_file_s3_key)[1] or ".pdf"
            local_sample_file = _download_s3(sample_file_s3_key, suffix=sample_ext)
            remaining_seconds = settings.verify_document_timeout_seconds - (time.monotonic() - started_at)
            if remaining_seconds <= 0:
                raise _DeadlineExceeded(settings.verify_document_timeout_seconds)
            result = _run_verify_pipeline_with_deadline(
                local_file,
                local_sample_file,
                remaining_seconds,
            )
            _patch_backend(
                f"/api/v1/internal/documents/{doc_id}",
                {
                    "ai_result": result["result"],
                    "accepted": result["accepted"],
                    "event_id": job_id,
                },
                request_id=job_id,
            )
            return {"job_id": job_id, "doc_id": doc_id, "status": "DONE", "accepted": result["accepted"]}
        finally:
            if local_file and os.path.exists(local_file):
                os.remove(local_file)
            if local_sample_file and os.path.exists(local_sample_file):
                os.remove(local_sample_file)

    def _fallback_after_deadletter(exc: Exception) -> dict[str, Any]:
        if _is_permanent_error(exc):
            reason = f"AI verify that bai do loi co dinh: {type(exc).__name__}."
        else:
            reason = f"AI verify that bai sau {settings.celery_task_max_retries} lan retry: {type(exc).__name__}."
        return _fallback_document_ai(doc_id, job_id, reason)

    return _run_idempotent_job(self, job_id, _execute, on_deadletter=_fallback_after_deadletter)


@app.task(bind=True, name="ai_worker.process_sample", max_retries=settings.celery_task_max_retries)
def process_sample(self, doc_type_id: str, file_s3_key: str):
    job_id = _sample_job_id(doc_type_id, file_s3_key)

    def _execute() -> dict[str, Any]:
        local_file = None
        try:
            ext = os.path.splitext(file_s3_key)[1] or ".pdf"
            local_file = _download_s3(file_s3_key, suffix=ext)
            _, pipeline_preprocess = _get_pipeline()
            pages = pipeline_preprocess.run(local_file)
            if not pages:
                raise ValueError("Khong doc duoc trang nao tu file mau")
            _patch_backend(
                f"/api/v1/internal/doc-types/{doc_type_id}",
                {"sample_markdown_url": file_s3_key, "event_id": job_id},
                request_id=job_id,
            )
            return {
                "job_id": job_id,
                "doc_type_id": doc_type_id,
                "sample_file_s3_key": file_s3_key,
                "page_count": len(pages),
                "status": "DONE",
            }
        finally:
            if local_file and os.path.exists(local_file):
                os.remove(local_file)

    return _run_idempotent_job(self, job_id, _execute)

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from billiard.exceptions import SoftTimeLimitExceeded

from src import worker


def test_patch_backend_raises_for_failed_callback(monkeypatch) -> None:
    response = httpx.Response(500, request=httpx.Request("PATCH", "http://backend/path"))
    client = MagicMock()
    client.patch.return_value = response
    context = MagicMock()
    context.__enter__.return_value = client
    context.__exit__.return_value = False
    monkeypatch.setattr(worker.httpx, "Client", MagicMock(return_value=context))

    with pytest.raises(httpx.HTTPStatusError):
        worker._patch_backend("/path", {"ok": True})


def test_run_idempotent_job_skips_succeeded_job(monkeypatch) -> None:
    callback = MagicMock()
    monkeypatch.setattr(worker, "_job_completed", lambda job_id: True)

    result = worker._run_idempotent_job(SimpleNamespace(), "job-1", callback)

    assert result == {"job_id": "job-1", "status": "SKIPPED_DUPLICATE"}
    callback.assert_not_called()


def test_run_idempotent_job_calls_deadletter_callback_after_max_retries(monkeypatch) -> None:
    monkeypatch.setattr(worker, "_job_completed", lambda job_id: False)
    monkeypatch.setattr(worker, "_mark_job_state", MagicMock())
    deadletter = MagicMock()
    on_deadletter = MagicMock(return_value={"status": "FALLBACK_MANUAL_REVIEW"})
    monkeypatch.setattr(worker, "_deadletter_job", deadletter)
    task = SimpleNamespace(
        request=SimpleNamespace(retries=worker.settings.celery_task_max_retries),
        name="task-name",
    )

    mark_job_state = worker._mark_job_state

    result = worker._run_idempotent_job(
        task,
        "job-1",
        MagicMock(side_effect=RuntimeError("boom")),
        on_deadletter=on_deadletter,
    )

    assert result == {"status": "FALLBACK_MANUAL_REVIEW"}
    deadletter.assert_called_once()
    on_deadletter.assert_called_once()
    assert mark_job_state.call_args_list == [
        (("job-1", "running"),),
        (("job-1", "handled", {"status": "FALLBACK_MANUAL_REVIEW"}),),
    ]



def test_run_idempotent_job_skips_handled_job(monkeypatch) -> None:
    callback = MagicMock()
    monkeypatch.setattr(worker, "_job_completed", lambda job_id: True)

    result = worker._run_idempotent_job(SimpleNamespace(), "job-1", callback)

    assert result == {"job_id": "job-1", "status": "SKIPPED_DUPLICATE"}
    callback.assert_not_called()



def test_deadletter_job_stores_error_code_without_message(monkeypatch) -> None:
    rpush = MagicMock()
    client = SimpleNamespace(rpush=rpush)
    connection = MagicMock()
    connection.__enter__.return_value = SimpleNamespace(default_channel=SimpleNamespace(client=client))
    connection.__exit__.return_value = False
    monkeypatch.setattr(worker.app, "connection_for_write", MagicMock(return_value=connection))
    mark_job_state = MagicMock()
    monkeypatch.setattr(worker, "_mark_job_state", mark_job_state)

    error = worker.PermanentVisionVerifyError(
        "secret path C:\\tmp\\doc.pdf",
        error_code="empty_upload_pages",
    )

    worker._deadletter_job("job-1", "task-name", error)

    payload = json.loads(rpush.call_args.args[1])
    assert payload == {
        "job_id": "job-1",
        "task_name": "task-name",
        "error_type": "PermanentVisionVerifyError",
        "error_code": "empty_upload_pages",
    }
    mark_job_state.assert_called_once_with("job-1", "dead-letter", payload)



def test_retry_or_deadletter_sends_permanent_error_to_dlq_without_retry(monkeypatch) -> None:
    deadletter = MagicMock()
    monkeypatch.setattr(worker, "_deadletter_job", deadletter)
    retry = MagicMock(side_effect=RuntimeError("retry-called"))
    task = SimpleNamespace(request=SimpleNamespace(retries=0), name="task-name", retry=retry)

    error = worker.PermanentVisionVerifyError("bad input", error_code="bad_input")

    with pytest.raises(RuntimeError, match="bad input"):
        worker._retry_or_deadletter(task, "job-1", error)

    deadletter.assert_called_once_with("job-1", "task-name", error)
    retry.assert_not_called()


def test_run_verify_pipeline_with_deadline_rebuilds_permanent_error(monkeypatch) -> None:
    class FakeProcess:
        def __init__(self, target, args):
            args[0].put(("permanent_error", "empty_upload_pages"))

        def start(self):
            return None

        def join(self, timeout=None):
            return None

        def is_alive(self):
            return False

    monkeypatch.setattr(worker.mp, "Process", FakeProcess)

    with pytest.raises(worker.PermanentVisionVerifyError) as exc_info:
        worker._run_verify_pipeline_with_deadline("upload.pdf", "sample.pdf", 1.0)

    assert exc_info.value.error_code == "empty_upload_pages"



def test_run_verify_pipeline_with_deadline_terminates_slow_process(monkeypatch) -> None:
    class FakeProcess:
        def __init__(self, target, args):
            self.terminated = False

        def start(self):
            return None

        def join(self, timeout=None):
            return None

        def is_alive(self):
            return not self.terminated

        def terminate(self):
            self.terminated = True

    monkeypatch.setattr(worker.mp, "Process", FakeProcess)

    with pytest.raises(worker.RetryableVisionVerifyError, match="vuot qua 1 giay"):
        worker._run_verify_pipeline_with_deadline("upload.pdf", "sample.pdf", 1.0)



def test_retry_or_deadletter_retries_with_exponential_backoff() -> None:
    retry = MagicMock(side_effect=RuntimeError("retry-called"))
    task = SimpleNamespace(
        request=SimpleNamespace(retries=2),
        retry=retry,
    )
    error = RuntimeError("boom")

    with pytest.raises(RuntimeError, match="retry-called"):
        worker._retry_or_deadletter(task, "job-1", error)

    retry.assert_called_once_with(
        exc=error,
        countdown=worker.settings.celery_task_retry_backoff_seconds * 4,
    )


def test_retry_or_deadletter_pushes_after_max_retries(monkeypatch) -> None:
    deadletter = MagicMock()
    monkeypatch.setattr(worker, "_deadletter_job", deadletter)
    task = SimpleNamespace(
        request=SimpleNamespace(retries=worker.settings.celery_task_max_retries),
        name="task-name",
    )
    error = RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        worker._retry_or_deadletter(task, "job-1", error)

    deadletter.assert_called_once_with("job-1", "task-name", error)


def test_fallback_document_ai_routes_manual_review(monkeypatch) -> None:
    patch_backend = MagicMock()
    monkeypatch.setattr(worker, "_patch_backend", patch_backend)

    result = worker._fallback_document_ai("doc-1", "job-1", "timeout")

    assert result == {
        "job_id": "job-1",
        "doc_id": "doc-1",
        "status": "FALLBACK_MANUAL_REVIEW",
        "accepted": False,
    }
    patch_backend.assert_called_once_with(
        "/api/v1/internal/documents/doc-1",
        {"ai_error": "timeout", "event_id": "job-1"},
        request_id="job-1",
    )


def test_verify_document_retries_on_timeout_before_fallback(monkeypatch) -> None:
    monkeypatch.setattr(worker, "_download_s3", lambda key, suffix: f"C:\\tmp\\{key.replace('/', '_')}{suffix}")
    monkeypatch.setattr(worker.os.path, "exists", lambda path: False)
    monkeypatch.setattr(worker, "_get_pipeline", lambda: (SimpleNamespace(run=lambda *_: (_ for _ in ()).throw(SoftTimeLimitExceeded())), None))
    monkeypatch.setattr(worker, "_job_completed", lambda job_id: False)
    monkeypatch.setattr(worker, "_mark_job_state", MagicMock())
    retry_or_deadletter = MagicMock(side_effect=RuntimeError("retry-called"))
    monkeypatch.setattr(worker, "_retry_or_deadletter", retry_or_deadletter)
    fallback = MagicMock(return_value={"status": "FALLBACK_MANUAL_REVIEW", "accepted": False})
    monkeypatch.setattr(worker, "_fallback_document_ai", fallback)

    with pytest.raises(RuntimeError, match="retry-called"):
        worker.verify_document.run("doc-1", "upload.pdf", "sample.pdf")

    retry_or_deadletter.assert_called_once()
    fallback.assert_not_called()


def test_verify_document_falls_back_after_timeout_retries_exhausted(monkeypatch) -> None:
    monkeypatch.setattr(worker, "_download_s3", lambda key, suffix: f"C:\\tmp\\{key.replace('/', '_')}{suffix}")
    monkeypatch.setattr(worker.os.path, "exists", lambda path: False)
    monkeypatch.setattr(worker, "_get_pipeline", lambda: (SimpleNamespace(run=lambda *_: (_ for _ in ()).throw(SoftTimeLimitExceeded())), None))
    fallback = MagicMock(return_value={"status": "FALLBACK_MANUAL_REVIEW", "accepted": False})
    monkeypatch.setattr(worker, "_fallback_document_ai", fallback)

    def run_until_deadletter(task, job_id, callback, *, on_deadletter=None):
        try:
            callback()
        except Exception as exc:  # noqa: BLE001
            return on_deadletter(exc)
        raise AssertionError("callback should fail")

    monkeypatch.setattr(worker, "_run_idempotent_job", run_until_deadletter)

    result = worker.verify_document.run("doc-1", "upload.pdf", "sample.pdf")

    assert result == {"status": "FALLBACK_MANUAL_REVIEW", "accepted": False}
    fallback.assert_called_once()

# AI Worker Runbook

## Runtime model

`apps/ai-worker` is one logical service with one image and one shared configuration source (`src/core/config.py`). Operators may run separate process commands from the same deployment footprint when needed:

| Responsibility | Command |
|---|---|
| API chat/RAG | `uvicorn src.main:app --host 0.0.0.0 --port 8001` |
| Document verify/sample jobs | `celery -A src.worker worker --loglevel=info` |
| Audit persistence | `python -m src.workers.audit_consumer --consumer <name>` |

## Required production configuration

Production startup fails fast unless these values are present and non-dev where applicable:

- `JWT_SECRET_KEY`
- `BACKEND_INTERNAL_API_URL`
- `BACKEND_INTERNAL_API_TOKEN`
- `REDIS_URL`
- the configured `LLM_PROVIDER` API key (`OPENAI_API_KEY`, `LLM_API_KEY`, or `ANTHROPIC_API_KEY`)
- `S3_ENDPOINT_URL`
- `S3_ACCESS_KEY_ID`
- `S3_SECRET_ACCESS_KEY`
- `S3_BUCKET_NAME`

Configure `JWT_ISSUER` and `JWT_AUDIENCE` when backend-issued tokens include those claims.

## Chat timeout and retry controls

| Variable | Default | Use |
|---|---:|---|
| `CHAT_LLM_TIMEOUT_SECONDS` | `25.0` | Per-call timeout passed to the chat LLM client; must be lower than `PIPELINE_INVOKE_TIMEOUT_SECONDS`. |
| `CHAT_LLM_MAX_RETRIES` | `2` | Provider-level retry count for transient chat LLM failures. |
| `CHAT_TOOL_TIMEOUT_SECONDS` | `10.0` | Timeout for each whitelisted read-only agent tool attempt; must be lower than `PIPELINE_INVOKE_TIMEOUT_SECONDS`. |
| `CHAT_TOOL_MAX_RETRIES` | `1` | Additional attempts for whitelisted read-only agent tools after transient failures. |
| `CHAT_TOOL_RETRY_BACKOFF_SECONDS` | `0.2` | Initial exponential backoff delay between read-only tool attempts. |

Admin/student chat does not retry the whole agent run. Admin write tools and student form-submission actions are not automatically retried.

## Health and readiness

| Endpoint | Use |
|---|---|
| `/healthz` | Liveness: process is running. |
| `/readyz` | Readiness: config, Redis, and backend dependency checks. Production responses omit per-dependency details. |
| `/metrics` | Lightweight JSON counters/gauges for smoke monitoring. |

## Queue and DLQ operations

Celery jobs use late ack, reject-on-worker-lost, prefetch `1`, time limits, bounded retries, exponential backoff, and Redis-backed job state keys.

- Job state key pattern: `ai-worker:job:<job-id>`.
- DLQ list: `CELERY_DLQ_KEY` (default `ai-worker:jobs:deadletter`); entries include `error_type` and sanitized `error_code` when available, not raw exception text.
- Sample processing now validates that the uploaded sample PDF/image can be preprocessed, then marks the sample file as ready; document verification compares upload and sample files directly with OpenAI `gpt-5` rather than relying on stored sample markdown.
- When both files are PDFs with extractable text, the verifier now performs a text-layer precheck first to lock field names, keep "same form but blank values" out of `structure_issues`, and reduce hallucinated missing fields before the vision pass.
- Document verification enforces `VERIFY_DOCUMENT_TIMEOUT_SECONDS` (default `150`) around the pipeline call. Deadline, model-response, and non-precheck transient failures remain retryable; when PDF text-layer precheck exists and the OpenAI vision request fails transiently, the verifier returns a degraded non-accepting result instead of retrying the whole job. The OpenAI HTTP timeout is derived below the verify budget, and Celery applies bounded exponential backoff before DLQ.
- Deterministic vision input failures, such as empty upload/sample pages or unencodable images, go directly to the DLQ without retry.
- When a document verification job reaches the DLQ, the worker also sends `ai_error` back to backend so the document routes to `ROUTED_STEP_0` for manual handling instead of staying in `PENDING_AI`.
- If a job reaches the DLQ, inspect the JSON entry, fix the root cause, then re-enqueue the original backend operation or Celery task with the same document/sample context.

## Audit stream operations

Chat audit events are transported through Redis Stream `chat:audit:events` and persisted idempotently to PostgreSQL `chat_audit_logs` by `src.workers.audit_consumer`.

- Consumer group: `audit-db-writers`.
- Dead-letter stream: `chat:audit:deadletter`.
- The consumer reclaims stale pending messages with `XAUTOCLAIM` when supported by the Redis client.
- Duplicate events are safe because inserts use `event_id` conflict handling.

## Rollback

1. Stop the API/worker/consumer processes for the bad release.
2. Deploy the previous AI Worker image with the same environment.
3. Check `/readyz`.
4. Inspect `ai-worker:jobs:deadletter` and `chat:audit:deadletter` for work created during the incident.
5. Replay or re-enqueue only after confirming backend callbacks are healthy.

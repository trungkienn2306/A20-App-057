# Kế hoạch production-readiness cho AI Worker

## Mục tiêu tổng quan

Đưa `apps/ai-worker` từ trạng thái chưa production-ready sang triển khai an toàn tối thiểu cho production. Hướng triển khai mới là giữ AI Worker như một service thống nhất, không tách thành 3 service độc lập. Các trách nhiệm API chat/RAG, xử lý job nền và audit/chat persistence vẫn cần có boundary rõ trong code/runtime, nhưng được vận hành trong cùng một service/deployment footprint để giảm độ phức tạp vận hành ban đầu.

## Nguyên tắc triển khai

- Không tách AI API, OCR/background worker và audit consumer thành 3 service độc lập.
- Vẫn tách rõ module, entrypoint hoặc process command nếu cần cho vận hành, nhưng ownership/config/deployment thuộc cùng AI Worker service.
- Ưu tiên production tối thiểu: config an toàn, queue/job processing bền vững, audit/chat persistence durable, auth/rate limit, observability, test/CI và runbook.
- Không đưa DB permission boundary riêng vào plan này; nếu sau này cần hardening sâu hơn thì tạo plan riêng.

## Thứ tự khuyến nghị

1. Chốt runtime thống nhất và ownership trong AI Worker.
2. Chuẩn hóa config/secrets.
3. Làm Celery/job processing bền vững.
4. Làm audit/chat persistence durable.
5. Nâng auth/cache/rate limit.
6. Observability/healthcheck.
7. CI/security/load tests.
8. Tài liệu vận hành và runbook.

---

## Phase 0: Chốt runtime thống nhất và ownership

### Mục tiêu

Giữ `apps/ai-worker` là một service thống nhất với boundary nội bộ rõ ràng cho từng trách nhiệm:

- API chat/RAG qua FastAPI.
- OCR/RAG background jobs qua Celery hoặc worker command trong cùng AI Worker service.
- Audit/chat persistence consumer như một module/command thuộc cùng AI Worker service.

### File/area likely touched

- `apps/ai-worker/src/main.py`
- `apps/ai-worker/src/worker.py`
- `apps/ai-worker/src/consumers/audit_consumer.py`
- `apps/ai-worker/src/api/`
- `apps/ai-worker/Dockerfile`
- `docker-compose.yml`
- Deployment manifests nếu có: `infra/` hoặc `.github/workflows/`

### Actions

- Chốt mô hình vận hành: một AI Worker service, nhiều module/entrypoint nội bộ nếu cần.
- Chuẩn hóa command chạy local/dev:
  - API: `uvicorn src.main:app`
  - Worker job: `celery -A src.worker worker`
  - Audit consumer: `python -m src.consumers.audit_consumer`
- Nếu deployment cần nhiều process, dùng cùng image/config/ownership thay vì tách thành các service độc lập.
- Health/readiness thể hiện trạng thái các dependency chính của AI Worker.

### Verification

- Có thể chạy từng command phục vụ dev/debug mà không cần tách service ownership.
- Docker Compose hoặc deployment config giữ AI Worker là một service logical thống nhất.
- API/worker/consumer dùng cùng config chuẩn và logging/correlation conventions.

### Dependencies

Không phụ thuộc phase khác. Làm đầu tiên để tránh tiếp tục trộn trách nhiệm trong code nhưng vẫn không over-engineer thành nhiều service độc lập.

---

## Phase 1: Config/secrets production-safe

### Mục tiêu

Hợp nhất config phân mảnh, loại bỏ dev defaults nguy hiểm, fail fast khi production thiếu secrets.

### File/area likely touched

- `apps/ai-worker/src/core/config.py`
- `apps/ai-worker/src/config.py` nếu tồn tại thì migrate/xóa dần
- `.env.example`
- `apps/ai-worker/pyproject.toml` hoặc `apps/ai-worker/requirements.txt`

### Actions

- Một nguồn config duy nhất: `src/core/config.py`.
- Bắt buộc validate trong `ENV=production`:
  - `BACKEND_INTERNAL_API_URL`
  - `BACKEND_INTERNAL_API_TOKEN`
  - `REDIS_URL`
  - `ANTHROPIC_API_KEY`
  - S3/MinIO credentials nếu worker đọc file.
- Cấm fallback secret/dev key ở production.
- Tách timeout/retry/concurrency/rate-limit thành config có default an toàn.
- Đảm bảo config dùng chung được cho API, Celery worker và audit consumer command.

### Verification

- Unit test config: production thiếu secret phải fail.
- Test không log secret.
- App boot ở dev với `.env.example`; production mock thiếu biến phải fail.

### Dependencies

Sau Phase 0, trước mọi xử lý queue/auth/job persistence.

---

## Phase 2: Queue/job processing đáng tin cậy

### Mục tiêu

Celery không mất job, không xử lý trùng gây hỏng dữ liệu, có retry/backoff/DLQ.

### File/area likely touched

- `apps/ai-worker/src/worker.py`
- `apps/ai-worker/src/tasks/ocr.py`
- `apps/ai-worker/src/tasks/rag.py`
- `apps/ai-worker/src/services/backend_client.py`
- Backend callback: `apps/backend/app/api/v1/documents.py` hoặc service tương ứng

### Actions

- Celery config:
  - `task_acks_late=True`
  - `task_reject_on_worker_lost=True`
  - `worker_prefetch_multiplier=1`
  - hard/soft time limits
  - bounded retries với exponential backoff + jitter
- Thêm idempotency key theo `document_id`/`job_id`.
- Lưu job state durable: pending/running/succeeded/failed/dead-letter.
- DLQ: Redis list/stream hoặc DB table cho job fail quá retry.
- Backend callback dùng HTTP client có timeout và `raise_for_status`.
- Không acknowledge nếu callback update thất bại.

### Verification

- Integration test:
  - worker crash giữa job -> job được retry.
  - callback 500 -> không mất job.
  - duplicate delivery -> không tạo duplicate result.
  - quá retry -> vào DLQ.
- Manual chaos test: kill worker trong lúc OCR.

### Dependencies

Cần Phase 1.

---

## Phase 3: Durable audit/chat persistence

### Mục tiêu

Redis Stream chỉ là transport, không là nơi lưu duy nhất. Audit/chat có lưu bền và replay được trong phạm vi AI Worker service thống nhất.

### File/area likely touched

- `apps/ai-worker/src/consumers/audit_consumer.py`
- `apps/ai-worker/src/services/audit_store.py`
- `apps/backend/app/models/`
- `apps/backend/app/api/v1/`
- Migrations backend nếu cần bảng mới

### Actions

- Consumer group Redis Stream với checkpoint/claim pending messages.
- Persist audit/chat messages vào PostgreSQL qua backend/internal API.
- Idempotent insert theo event id.
- Retention policy rõ cho Redis Stream.
- Alert khi pending/lag vượt ngưỡng.
- Consumer dùng cùng config/logging/metrics với AI Worker service, không tách service riêng.

### Verification

- Consumer restart vẫn tiếp tục từ pending.
- Duplicate stream event không duplicate DB.
- Redis mất dữ liệu sau khi persisted không mất audit.

### Dependencies

Sau Phase 0 và Phase 1. Có thể làm song song một phần với Phase 2 nếu backend internal API đã ổn định.

---

## Phase 4: Auth, cache invalidation, rate limiting

### Mục tiêu

Không chỉ decode JWT; enforce issuer/audience/expiry/role. Cache có invalidation rõ. Rate limit bao phủ endpoint tốn tài nguyên.

### File/area likely touched

- `apps/ai-worker/src/core/security.py`
- `apps/ai-worker/src/api/dependencies.py`
- `apps/ai-worker/src/services/cache.py`
- `apps/backend/app/services/redis_rate_limit.py`

### Actions

- Verify JWT signature, `exp`, `iss`, `aud`, role/scope.
- Internal API dùng service token riêng, rotation-ready.
- Cache key versioning theo document/version/permission.
- Invalidate cache khi document update/delete/reindex.
- Rate limit theo user/IP/route/model-cost cho chat/RAG/OCR enqueue.

### Verification

- Token hết hạn/sai audience/sai role bị từ chối.
- Update document làm RAG cache miss/reindex.
- Load nhẹ không vượt quota; endpoint đắt bị throttle.

### Dependencies

Sau Phase 1. Cache invalidation có thể phụ thuộc Phase 2/3 nếu dùng job/event để reindex hoặc persist audit.

---

## Phase 5: Healthcheck, metrics, logs, tracing

### Mục tiêu

Biết AI Worker sống, sẵn sàng, đang backlog, lỗi gì, correlation id xuyên suốt.

### File/area likely touched

- `apps/ai-worker/src/api/health.py`
- `apps/ai-worker/src/core/logging.py`
- `apps/ai-worker/src/core/metrics.py`
- `apps/backend/app/middleware/correlation_id.py`

### Actions

- `/healthz`: process alive.
- `/readyz`: DB/Redis/backend/API key dependency check.
- Metrics:
  - queue length, retries, DLQ count
  - job duration/failure rate
  - chat latency/token usage/cache hit rate
  - audit consumer lag
- Structured JSON logs, no secrets, include correlation id/job id/user id hashed.
- Dùng cùng logging/metrics conventions cho API, worker job và audit consumer.

### Verification

- Prometheus scrape hoặc metrics endpoint hoạt động.
- Readiness fail khi Redis/DB/backend dependency down.
- Log trace được một request từ backend -> worker -> callback.

### Dependencies

Sau Phase 0/1; nên hoàn thành trước staging soak test.

---

## Phase 6: CI, security, load và release gates

### Mục tiêu

Không cho merge nếu production-readiness regress.

### File/area likely touched

- `.github/workflows/`
- `apps/ai-worker/tests/`
- `apps/ai-worker/pyproject.toml`
- `apps/ai-worker/requirements.txt`

### Actions

- Test bắt buộc:
  - unit config/auth/idempotency
  - integration Redis/Celery/backend callback
  - contract test internal API
  - security scan dependencies/secrets
  - load smoke cho chat/RAG/OCR enqueue
- Coverage target 80% cho code mới.
- CI build image và chạy migration/test matrix nếu có migration backend liên quan.

### Verification

- CI xanh trên PR.
- Secret scan không phát hiện token.
- Load smoke đạt SLO tối thiểu đã chốt.

### Dependencies

Sau các phase code chính; có thể scaffold test từ Phase 1.

---

## Phase 7: Runbook và staging rollout

### Mục tiêu

Có thể vận hành, rollback, xử lý DLQ và incident cho AI Worker service thống nhất.

### File/area likely touched

- `docs/project/en/ai_worker_runbook.md`
- `docs/project/en/architecture_documentation.md`
- `docs/project/en/rag.md`
- `docs/project/en/student_agent.md`

### Actions

- Runbook mô tả cách chạy API, worker job và audit consumer trong cùng AI Worker service/deployment.
- Quy trình retry DLQ, replay audit stream, rotate secrets, scale worker concurrency, rollback.
- Staging rollout checklist: config, migrations nếu có, smoke test, metrics/log dashboards.

### Verification

- Staging deploy theo một AI Worker service logical thống nhất.
- Soak test 24h hoặc tối thiểu một chu kỳ nghiệp vụ.
- Runbook đủ để xử lý DLQ, rotate secrets, scale worker, rollback.

---

## Những việc nên defer

- Tách AI API/OCR worker/audit consumer thành các service độc lập.
- DB permission boundary/hardening chuyên sâu cho AI Worker.
- Multi-region/high availability phức tạp.
- Tối ưu model routing nâng cao.
- Realtime streaming UX nếu chưa bắt buộc.
- Fine-grained admin agent automation ngoài service API.
- Full OpenTelemetry distributed tracing nếu metrics/log correlation đã đủ cho release đầu.
- Tự xây workflow engine thay Celery; chỉ xem xét khi Celery không đáp ứng sau production telemetry.

---

## Definition of Done cho production tối thiểu

- AI Worker là một service thống nhất, có boundary nội bộ rõ cho API, worker job và audit consumer.
- Production config fail-fast, không dev secret/default nguy hiểm.
- Job OCR/RAG có ack-late, retry/backoff, timeout, idempotency, DLQ.
- Audit/chat persisted durable ngoài Redis.
- JWT verify đầy đủ; internal API có auth riêng.
- Cache invalidation và rate limit đủ cho endpoint tốn tài nguyên.
- Health/readiness/metrics/log correlation đủ để trực ca.
- CI có unit/integration/security/load smoke và chặn merge khi fail.
- Runbook mô tả vận hành, retry DLQ, rotate secrets, scale worker và rollback.

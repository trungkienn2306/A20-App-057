# Deployment Topology

This document describes the deployment topology for the Academic Document Workflow Management system.

## Final deployment decision

The target deployment uses Docker Compose on the VPS, with Cloudflare DNS and Cloudflare Tunnel in front of the application origin:

- Use **Cloudflare DNS** with proxied public hostnames for browser traffic.
- Use **Cloudflare Tunnel** (`cloudflared`) as the internet-facing ingress path to the VPS origin.
- Use **Caddy** as the HTTP origin reverse proxy inside the VPS; public TLS is terminated by Cloudflare before traffic reaches Caddy.
- Route internal service-to-service traffic over private Docker networks using Compose service names, not public host ports.
- Add an application **migration runner** that runs database migrations before the backend accepts traffic.
- Add a one-shot **MinIO bootstrap** job that creates required buckets, scoped users, bucket policies, and verifies object access before S3 consumers start.
- Add **Loki** for centralized logs.
- Add **Grafana** for dashboards and log exploration.
- Add scheduled **backup jobs** for persistent stores and deployment state.
- Do **not** expose internal service ports directly to the host or public internet.
- Secret management is **not decided yet**. Production deployment must not proceed until a secret storage and rotation strategy is selected.

## Target production topology

```mermaid
flowchart TB
    subgraph internet[Internet]
        users[Students / Staff / Admins]
    end

    subgraph publicEdge[Public edge]
        dns[Cloudflare DNS\nproxied hostnames]
        tunnel[Cloudflare Tunnel\ncloudflared service]
    end

    subgraph vpsOrigin[VPS origin]
        caddy[Caddy\nHTTP origin reverse proxy\nhost :80/:443]
    end

    subgraph privateOps[Private ops access]
        opsAccess[VPN / IP allowlist / SSO]
        opsRoutes[Ops-only routes through Caddy]
    end

    subgraph appRuntime[Application runtime]
        frontend[frontend\nNext.js UI\ninternal :3000]
        backend[backend\nFastAPI API\ninternal :8000]
        aiWorker[ai-worker\nChat / RAG / callbacks\ninternal :8001]
        aiWorkerCelery[ai-worker-celery\nDocument verification and sample jobs]
        migrationRunner[migration-runner\nAlembic one-shot job]
        minioBootstrap[minio-bootstrap\nS3 buckets, users, policies]
    end

    subgraph appData[Application data plane]
        postgres[(postgres\nApplication PostgreSQL)]
        redis[(redis\nCache, rate limit, streams)]
        minio[(minio\nS3-compatible object storage)]
        neo4j[(neo4j\nRAG graph store)]
    end

    subgraph llmObs[LLM observability]
        langfuseWeb[langfuse-web\nadmin-only UI/API]
        langfuseWorker[langfuse-worker]
        langfuseDb[(langfuse-db\nLangfuse PostgreSQL)]
        clickhouse[(clickhouse\nLangfuse analytics)]
    end

    subgraph platformObs[Platform observability]
        logCollector[Log collector\nPromtail / Alloy / Docker logging driver]
        loki[(loki\nLog storage)]
        grafana[grafana\nadmin-only dashboards]
    end

    subgraph backupPlane[Backup plane]
        backupJobs[backup jobs\nscheduled internal tasks]
        backupTarget[(encrypted off-host backup target)]
    end

    subgraph external[External providers]
        llm[LLM provider]
        jina[Jina rerank]
    end

    users --> dns --> tunnel --> caddy
    caddy --> frontend
    caddy --> backend
    caddy --> aiWorker

    opsAccess --> opsRoutes
    opsRoutes --> grafana
    opsRoutes --> langfuseWeb
    opsRoutes --> minio

    frontend --> backend
    frontend --> aiWorker

    migrationRunner --> postgres
    minioBootstrap --> minio
    backend --> postgres
    backend --> redis
    minioBootstrap -. gates startup .-> backend
    minioBootstrap -. gates startup .-> aiWorker
    minioBootstrap -. gates startup .-> langfuseWeb
    minioBootstrap -. gates startup .-> langfuseWorker
    backend --> minio

    aiWorker --> backend
    aiWorker --> postgres
    aiWorker --> redis
    aiWorker --> minio
    aiWorker --> neo4j
    aiWorker --> langfuseWeb
    aiWorker --> llm
    aiWorker --> jina
    aiWorkerCelery --> backend
    aiWorkerCelery --> redis
    aiWorkerCelery --> minio
    aiWorkerCelery --> llm

    langfuseWeb --> langfuseWorker
    langfuseWeb --> langfuseDb
    langfuseWeb --> clickhouse
    langfuseWeb --> redis
    langfuseWeb --> minio
    langfuseWorker --> langfuseDb
    langfuseWorker --> clickhouse
    langfuseWorker --> redis
    langfuseWorker --> minio

    logCollector --> loki
    caddy -. logs .-> logCollector
    frontend -. logs .-> logCollector
    backend -. logs .-> logCollector
    aiWorker -. logs .-> logCollector
    migrationRunner -. logs .-> logCollector
    langfuseWeb -. logs .-> logCollector
    langfuseWorker -. logs .-> logCollector
    grafana --> loki

    backupJobs --> postgres
    backupJobs --> minio
    backupJobs --> neo4j
    backupJobs --> langfuseDb
    backupJobs --> clickhouse
    backupJobs --> loki
    backupJobs --> backupTarget
```

## Exposure model

Cloudflare Tunnel is the public ingress path for production. Browser traffic reaches Cloudflare DNS, is proxied through Cloudflare Tunnel, and then reaches the VPS origin where Caddy routes HTTP requests to internal Compose services. Internal service-to-service traffic goes through private Docker networks by Compose service name, such as `backend:8000`, `ai-worker:8001`, `postgres:5432`, `redis:6379`, `minio:9000`, and `neo4j:7687`. Every non-edge service should stay off public host ports and be reachable only by service name or through authenticated Caddy routes when explicitly required.

| Service | Publicly exposed? | Access path | Notes |
|---|---:|---|---|
| Cloudflare Tunnel (`cloudflared`) | Yes | Cloudflare proxied hostnames to the VPS origin | Internet-facing ingress path; do not store or document tunnel tokens in the repo. |
| `caddy` | Origin only | Host ports `${CADDY_HTTP_PORT:-80}` and `${CADDY_HTTPS_PORT:-443}` behind Cloudflare Tunnel | Origin reverse proxy. Defaults to `80`/`443`; Caddy site blocks are HTTP-only because public TLS terminates at Cloudflare. |
| `frontend` | No direct port | Caddy, for example `https://app.example.com` | Remove direct `3000:3000` host binding in production. |
| `backend` | No direct port | Caddy, for example `/api/*` or `https://api.example.com` | Remove direct `8000:8000`; keep backend on private network. |
| `ai-worker` | No direct port | Caddy only for approved chat/RAG routes | Remove direct `8001:8001`; WebSocket proxying must be tested through Caddy. |
| `ai-worker-celery` | No | Internal Docker network plus dedicated outbound egress network | Consumes Redis Celery queues for document verification and sample-template processing, calls the LLM provider for vision verification, and has no HTTP route. |
| `postgres` | No | Internal Docker network only | Remove `5432` host binding in production. |
| `redis` | No | Internal Docker network only | Remove `6379` host binding in production. |
| `minio` API | Usually no direct port | Internal only, or Caddy route only if browser presigned URLs require it | Public object access is blocked until the design confirms presigned-only operations, no anonymous listing, least-privilege bucket policy, restricted verbs/paths, and correct `S3_PUBLIC_ENDPOINT_URL`, CORS, and TLS hostname. |
| `minio` console | No public access | Private ops access only | Require private-network access or SSO with MFA; do not rely on basic auth alone. |
| `neo4j` browser/Bolt | No | Internal/admin only | Do not expose `7474` or `7687` publicly. |
| `langfuse-web` | Admin-only | Private ops route through Caddy if needed | Update `NEXTAUTH_URL` to the protected route if exposed. |
| `langfuse-worker` | No | Internal only | Background worker, no public route. |
| `langfuse-db` | No | Internal only | Langfuse metadata database. |
| `clickhouse` | No | Internal only | Langfuse analytics store. |
| `loki` | No | Internal only | Grafana and log collector should be the only clients. |
| `grafana` | Admin-only | Private ops route through Caddy | Do not leave default admin credentials. |
| `migration-runner` | No | One-shot internal job | Fails deployment if migrations fail. |
| `minio-bootstrap` | No | One-shot internal job | Creates required MinIO buckets, scoped users, policies, and access checks before S3 consumers start. |
| `backup jobs` | No | Internal scheduled jobs | Must write to encrypted off-host backup storage. |

## Cloudflare and Caddy routing model

Cloudflare publishes the public HTTPS hostnames and forwards them through the Cloudflare Tunnel to Caddy on the VPS. Caddy uses HTTP site blocks for the origin hostnames and reverse-proxies to Compose service names.

| Public route | Caddy upstream | Access policy | Notes |
|---|---|---|---|
| `https://example.com` and `https://app.example.com` | `frontend:3000` | Public | Main web UI; both origins must be included in backend CORS when both are supported. |
| `https://api.example.com` | `backend:8000` | Public app API | Keep rate limiting and backend auth enabled. |
| `https://ai.example.com/api/v1/student-chat*` and `https://ai.example.com/api/v1/admin-chat*` | `ai-worker:8001` | Public only for approved chat/RAG endpoints | Must support WebSocket upgrade through Cloudflare Tunnel and Caddy. |
| `https://s3.example.com` | `minio:9000` | Optional, only if browser-facing presigned URLs require it | Block this route until presigned-only access, no anonymous listing, least-privilege bucket policy, restricted verbs/paths, `S3_PUBLIC_ENDPOINT_URL`, CORS, and TLS are confirmed. |
| `https://grafana.example.com` | `grafana:3000` | Private ops only | Protect with private-network access or SSO with MFA; do not rely on basic auth alone. |
| `https://langfuse.example.com` | `langfuse-web:3000` | Private ops only | Protect with private-network access or SSO with MFA; set `NEXTAUTH_URL` to this URL if used. |
| `https://minio-console.example.com` | `minio:9001` | Private ops only | Avoid exposing the console unless operationally required; require private-network access or SSO with MFA if routed. |

If path-based routing is used instead of subdomains, the frontend build-time values must match the final public paths:

- `NEXT_PUBLIC_API_BASE_URL`
- `NEXT_PUBLIC_STUDENT_CHAT_API_URL`
- `NEXT_PUBLIC_STUDENT_CHAT_WS_URL`
- `NEXT_PUBLIC_ADMIN_CHAT_API_URL`
- `NEXT_PUBLIC_ADMIN_CHAT_WS_URL`

## Internal service boundaries

| Boundary | Services | Responsibility |
|---|---|---|
| Public edge | `caddy` | TLS termination, HTTP routing, WebSocket proxying, security headers, and the only public host ports. |
| Application runtime | `frontend`, `backend`, `ai-worker`, `ai-worker-celery` | User UI, REST APIs, chat/RAG APIs, internal callbacks, and queued AI document/sample jobs. |
| Migration | `migration-runner` | Runs app database migrations before backend/AI worker traffic starts. |
| Storage bootstrap | `minio-bootstrap` | Creates and verifies application and Langfuse object-storage buckets, users, and policies before S3 consumers start. |
| Data plane | `postgres`, `redis`, `minio`, `neo4j`, `langfuse-db`, `clickhouse` | Persistent app state, cache/streams, object storage, graph/RAG, Langfuse storage. |
| LLM observability | `langfuse-web`, `langfuse-worker` | LLM trace capture and review. |
| Platform observability | `loki`, `grafana`, log collector | Centralized container/platform logs and dashboards. |
| Backup plane | backup jobs and backup target | Scheduled backups and restore support for stateful services. |

## Migration and bootstrap requirements

The migration runner should be a one-shot internal service that runs before `backend` and `ai-worker` accept traffic.

- Run `alembic upgrade head` against the main application PostgreSQL database.
- Use the same application database credentials as the backend.
- Fail the deployment when migrations fail.
- Be safe to rerun and avoid multiple concurrent migration runners.
- Make backend startup depend on successful migration completion, not only PostgreSQL health.
- Treat Langfuse and ClickHouse migrations separately; those are normally handled by the Langfuse containers.

The MinIO bootstrap job should run after MinIO is healthy and before services that use object storage start.

- Create the application bucket from `S3_BUCKET_NAME` and the Langfuse bucket from `LANGFUSE_S3_BUCKET`.
- Create bucket-scoped users from `S3_ACCESS_KEY_ID` and `LANGFUSE_S3_ACCESS_KEY_ID`.
- Reject scoped access keys that match `MINIO_ROOT_USER` or reuse the same access key for both the application and Langfuse buckets.
- Attach least-privilege bucket policies for list, read, write, delete, and multipart object operations in the matching bucket only.
- Verify scoped credentials by listing the bucket and writing, reading, and deleting a bootstrap object.
- Recreate scoped users only when verification with the configured secret fails, so deployments support credential rotation without unnecessary user churn.

## Observability topology

Loki and Grafana cover platform logs and dashboards. Langfuse remains the LLM trace system and is not a replacement for infrastructure observability.

| Component | Role | Exposure |
|---|---|---|
| Log collector | Collects container logs from Caddy, frontend, backend, ai-worker, migration-runner, Langfuse, PostgreSQL, Redis, MinIO, Neo4j, Loki, and Grafana. | Internal only. |
| Loki | Stores and queries logs. | Internal only. |
| Grafana | Dashboards and log exploration. | Private ops route only. |
| Langfuse | LLM traces, cost/model metadata, and chat/RAG observability. | Private ops route only. |

Required log labels:

- service name
- environment
- container name
- request or correlation ID where available

Do not log JWTs, API keys, uploaded document contents, LLM secrets, MinIO credentials, internal API tokens, or raw sensitive prompts/responses beyond the intended Langfuse trace policy.

## Backup topology

Backups must be encrypted, stored off-host, versioned or immutable where possible, and restore-tested. Backup encryption keys and restore credentials must be managed separately from the backup data and scoped to the minimum services needed.

| Store | Backup expectation |
|---|---|
| Main PostgreSQL | Scheduled logical dump and/or physical backup with restore drill. |
| Langfuse PostgreSQL | Scheduled dump if Langfuse traces are production-relevant. |
| ClickHouse | Backup plan for Langfuse event/trace analytics if retention matters. |
| MinIO | Bucket/object backup or replication for uploaded documents and Langfuse objects. |
| Neo4j | Graph dump/export plus restore procedure. |
| Redis | Optional AOF/RDB backup if audit streams or queues must survive restarts. |
| Loki | Retention and backup policy based on incident/audit requirements. |
| Caddy config/data | Back up Caddy config and certificate/account data if self-managed. |
| Grafana | Back up dashboards, datasources, users, and config unless provisioned from files. |

A backup plan is incomplete until restore ownership, retention, encryption key custody, backup-job secret scope, storage location, access reviews, and restore validation are documented.

## Secret management status

Secret management is not decided yet. Production deployment must not proceed until the team chooses a secret storage, runtime injection path, rotation process, revocation process, break-glass access model, auditability model, and startup validation rules for missing or weak secrets.

`.env` files are acceptable for local development and Compose testing only. They are not the final production secret-management design.

For Compose production bootstrap before a dedicated secret manager exists:

1. Run `python scripts/generate_prod_env_secrets.py --output .env.prod` to create a private, gitignored env file from `.env.prod.example`.
2. Manually replace routing domains, CIDR allowlists, provider API keys, backup target, and encryption key identifiers.
3. Run `python scripts/generate_prod_env_secrets.py --check --env-file .env.prod` and `docker compose --env-file .env.prod -f docker-compose.prod.yml config` before deployment.
4. Rotate any real provider tokens that were previously stored in local `.env` files before using them in production.

Secrets that need production handling include:

- `JWT_SECRET_KEY`
- `BACKEND_API_KEY`
- `BACKEND_INTERNAL_API_TOKEN`
- PostgreSQL passwords
- Redis password if enabled
- MinIO root/access keys
- Neo4j password
- Langfuse `NEXTAUTH_SECRET`, `SALT`, `ENCRYPTION_KEY`, PostgreSQL password, and bucket-scoped S3 keys
- ClickHouse password
- LLM provider API keys for chat, ingest, answer generation, and embeddings
- Jina rerank API key
- Grafana admin credentials
- Restic backup password and external backup credentials
- Caddy admin/basic-auth credentials if used

## Compose implementation status

`docker-compose.yml` remains the development baseline and still publishes service ports directly for local testing. `docker-compose.prod.yml` implements the production topology with Caddy as the only host port publisher, explicit private networks, a one-shot `migration-runner`, Loki/Grafana observability, Promtail file-based log shipping, and backup services.

| Service | Development compose | Production compose |
|---|---|---|
| Cloudflare Tunnel (`cloudflared`) | Not present | Runs on the VPS as a system service outside Compose and forwards Cloudflare proxied hostnames to the Caddy origin. |
| `caddy` | Not present | Origin reverse proxy, mapping `${CADDY_HTTP_PORT:-80}:80` and `${CADDY_HTTPS_PORT:-443}:443` on the VPS; routes to internal services by service name. |
| `frontend` | Publishes `3000:3000` | No direct host port; Caddy routes to `frontend:3000`. |
| `backend` | Publishes `8000:8000` | No direct host port; Caddy routes to `backend:8000`; startup depends on successful `migration-runner`. |
| `ai-worker` | Publishes `8001:8001` | No direct host port; Caddy routes only approved chat/health endpoints to `ai-worker:8001`; readiness uses `/readyz`. |
| `postgres` | Publishes `${POSTGRES_PORT:-5432}:5432` | No host port; internal network only. |
| `redis` | Publishes `${REDIS_PORT:-6379}:6379` | No host port; internal network only. |
| `minio` | Publishes `${MINIO_PORT:-9000}:9000`, `${MINIO_CONSOLE_PORT:-9001}:9001` | No direct host port; production S3 browser access remains blocked unless separately routed and approved; buckets, scoped users, policies, and access checks are handled by `minio-bootstrap`. |
| `neo4j` | Publishes `${NEO4J_BROWSER_PORT:-7474}:7474`, `${NEO4J_BOLT_PORT:-7687}:7687` | No host port; internal/admin access only. |
| `langfuse-web` | Publishes `3001:3000` | No host port; protected Caddy ops route only. |
| `grafana` | Not present | No host port; protected Caddy ops route only. |
| `loki` | Not present | No host port; internal log store. |
| `promtail` | Not present | Reads Docker JSON log files without mounting the Docker socket and ships to Loki. |
| `backup-dry-run` / `backup` | Not present | Profile-gated backup helpers; `backup-dry-run` validates backup inputs, and `backup` writes database dumps, stateful volume artifacts, compressed archive, and Restic off-host upload. |

## Temporary SSH image deployment

`scripts/deploy.sh` is a temporary deployment path for environments that cannot yet let the server clone the private repository or pull from a container registry. It deploys the current local Git branch by building the production application images locally, saving them to an archive, copying the archive and runtime Compose files over SSH, loading the images on the server, and running `docker compose up -d --no-build` with an image override file. The script defaults to SSH host alias `a20-prod`, deploy root `/opt/a20-app-057`, and `.env.prod`, and it requires Docker, Git, SSH, SCP, tar, and gzip on the operator machine.

This script is operationally useful for bootstrap or demos, but it is not the target team deployment model. The preferred production path is CI-built images published to a registry and pulled by the server, or a server-side deploy key that lets the host clone an approved branch. `.env.prod` remains a private runtime file and must not be committed or stored in the image archive beyond the target server handoff.

## Production caveats

- Cloudflare is the public TLS edge; Caddy is the HTTP origin reverse proxy behind Cloudflare Tunnel. Production defaults to host ports `80`/`443`; local smoke tests may set `CADDY_HTTP_PORT` and `CADDY_HTTPS_PORT` when those ports are unavailable.
- Cloudflare Tunnel credentials and install tokens are operational secrets and must not be committed or documented.
- WebSocket routing for student and admin chat must be tested through Cloudflare Tunnel and Caddy.
- MinIO presigned URLs require correct `S3_PUBLIC_ENDPOINT_URL`, CORS, TLS hostname, browser access path, presigned-only access, no anonymous listing, least-privilege bucket policy, and restricted verbs/paths.
- `S3_ACCESS_KEY_ID` and `LANGFUSE_S3_ACCESS_KEY_ID` must be distinct bucket-scoped credentials and must not match `MINIO_ROOT_USER`.
- Langfuse `NEXTAUTH_URL` must match its protected Caddy route if Langfuse is exposed to operators.
- Grafana, Langfuse, and MinIO console must use private-network access or SSO with MFA; do not rely on basic auth alone.
- Docker Compose on one host is not highly available; this is an accepted limitation unless the deployment moves to a multi-node orchestrator.
- Health checks should distinguish liveness from readiness before Caddy routes traffic to services.
- Default credentials and fallback secrets in Compose must be removed, replaced, and rotated before production use.

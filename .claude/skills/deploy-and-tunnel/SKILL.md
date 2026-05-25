---
name: deploy-and-tunnel
description: "Use when deploying this repository to production via scripts/deploy.sh, updating production env values, or accessing internal production services through SSH tunnels instead of changing public exposure."
---

# Deploy and Tunnel

Use this skill for this repository when you need to:

- deploy the current branch to production on `a20-prod`
- update production runtime variables in `.env.prod`
- restart or recreate services after env changes
- access internal services from your machine through SSH tunnels
- avoid changing public exposure rules just to inspect internal tools

## Core Principles

1. **Prefer deploy script over ad hoc docker commands** for full application deploys.
2. **Treat `.env.prod` as sensitive** and only update the exact keys required.
3. **Prefer SSH tunnels over widening public access** for Langfuse, Grafana, MinIO, databases, and internal APIs.
4. **Verify service health after changes** using `docker compose ps`, health endpoints, and recent logs.
5. **Be careful with Caddy allowlists**: this stack sits behind Cloudflare, so `remote_ip` rules can be misleading for browser access.

## Production Layout

- SSH host: `a20-prod`
- Remote root: `/opt/a20-app-057/current`
- Local env file: `F:\A20-App-057\.env.prod`
- Remote env file: `/opt/a20-app-057/current/.env.prod`
- Compose file: `/opt/a20-app-057/current/docker-compose.prod.yml`
- Deploy image override: `/opt/a20-app-057/current/docker-compose.deploy-images.yml`
- Main deploy entrypoint: `scripts/deploy.sh`

## 1. Full Production Deploy

Run the repository deploy script from the repo root:

```bash
bash "scripts/deploy.sh"
```

If Bash fails with `set: pipefail\r: invalid option name`, run a temporary LF-normalized copy without changing the repo file:

```bash
bash -lc "tr -d '\r' < scripts/deploy.sh > /tmp/a20-deploy.sh && bash /tmp/a20-deploy.sh"
```

### Windows PowerShell vs Bash/WSL SSH

`ssh a20-prod` can work in PowerShell while failing inside Bash/WSL, because PowerShell uses `C:\Users\DELL\.ssh\config` and WSL uses `~/.ssh/config`. The deploy script runs `ssh`/`scp` from Bash, so verify Bash SSH specifically before deploy:

```bash
bash -lc "ssh -o BatchMode=yes -o ConnectTimeout=10 a20-prod 'echo ssh-ok'"
```

If Bash reports `Could not resolve hostname a20-prod` or `Host key verification failed`, sync the existing Windows SSH material into WSL and retry:

```bash
bash -lc "install -m 700 -d ~/.ssh && cp /mnt/c/Users/DELL/.ssh/a20_app_057_rsa ~/.ssh/a20_app_057_rsa && chmod 600 ~/.ssh/a20_app_057_rsa && cat > ~/.ssh/config <<'EOF'
Host a20-prod
    HostName e1.chiasegpu.vn
    Port 18367
    User ubuntu
    IdentityFile ~/.ssh/a20_app_057_rsa
    IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config
cp /mnt/c/Users/DELL/.ssh/known_hosts ~/.ssh/known_hosts
chmod 600 ~/.ssh/known_hosts
ssh -o BatchMode=yes -o ConnectTimeout=10 a20-prod 'echo ssh-ok'"
```

What the script does:

1. validates `.env.prod` and `docker-compose.prod.yml`
2. builds local images for:
   - `migration-runner`
   - `backend`
   - `ai-worker`
   - `frontend`
3. saves images to an archive
4. copies runtime files and images to `a20-prod`
5. loads images remotely
6. pulls third-party images remotely
7. runs `docker compose up -d --no-build`

### Post-deploy checks

Verify status on the server:

```bash
ssh a20-prod "docker compose --env-file /opt/a20-app-057/current/.env.prod -f /opt/a20-app-057/current/docker-compose.prod.yml -f /opt/a20-app-057/current/docker-compose.deploy-images.yml ps"
```

Check key app health:

```bash
ssh a20-prod "docker logs --tail 80 ai20k_backend_prod 2>&1"
ssh a20-prod "docker logs --tail 80 ai20k_ai_worker_prod 2>&1"
ssh a20-prod "docker logs --tail 80 ai20k_frontend_prod 2>&1"
```

## 2. Updating Production Env Safely

When changing production secrets or config:

1. update the local `F:\A20-App-057\.env.prod`
2. update `/opt/a20-app-057/current/.env.prod` on the server if the change must take effect immediately
3. recreate only the service(s) that consume those variables

Important:

- `scripts/deploy.sh` always copies the local `F:\A20-App-057\.env.prod` to the server during full deploy
- if you change only the remote env file, the next full deploy can overwrite that change with stale local values

Example targets:

- `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` → recreate `ai-worker`
- frontend `NEXT_PUBLIC_*` vars → full deploy or rebuild frontend image
- Caddy routing vars → recreate `caddy`
- database credentials → rotate the actual database user password first, then update `.env.prod`, then recreate dependent services

### Remote env update pattern

Use a surgical replacement, not a full rewrite.

```bash
ssh a20-prod "python3 - <<'PY'
from pathlib import Path
p = Path('/opt/a20-app-057/current/.env.prod')
text = p.read_text(encoding='utf-8')
old = 'OLD_LINE'
new = 'NEW_LINE'
if old not in text:
    raise SystemExit('expected line not found')
p.write_text(text.replace(old, new, 1), encoding='utf-8')
print('updated')
PY"
```

### Recreate one service after env change

```bash
ssh a20-prod "cd /opt/a20-app-057/current && docker compose --env-file .env.prod -f docker-compose.prod.yml -f docker-compose.deploy-images.yml up -d ai-worker && docker compose --env-file .env.prod -f docker-compose.prod.yml -f docker-compose.deploy-images.yml ps ai-worker"
```

## 3. SSH Tunnel First for Internal Access

For internal tools, prefer tunnels instead of opening public access.

### Resolve container IPs before tunneling

Container IPs can change after `docker compose up` or service recreation, so resolve them first:

```bash
ssh a20-prod "docker inspect --format '{{.Name}} {{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' ai20k_frontend_prod ai20k_backend_prod ai20k_ai_worker_prod ai20k_langfuse_prod ai20k_grafana_prod ai20k_minio_prod ai20k_postgres_prod ai20k_redis_prod ai20k_neo4j_prod ai20k_langfuse_clickhouse_prod ai20k_langfuse_db_prod"
```

### Known localhost mappings

These port mappings worked in one verified session after resolving live container IPs:

| Local | Remote target | Purpose |
|---|---|---|
| `3000` | `172.18.0.7:3000` | frontend |
| `3002` | `172.18.0.3:3000` | langfuse-web |
| `3003` | `172.18.0.6:3000` | grafana |
| `8000` | `172.18.0.2:8000` | backend |
| `8001` | `172.18.0.5:8001` | ai-worker |
| `9002` | `172.19.0.12:9000` | minio api |
| `5433` | `172.19.0.6:5432` | app postgres |
| `5434` | `172.19.0.9:5432` | langfuse postgres |
| `6380` | `172.19.0.7:6379` | redis |
| `7688` | `172.19.0.5:7687` | neo4j bolt |
| `8123` | `172.19.0.2:8123` | clickhouse http |

Regenerate these targets whenever services are recreated.

### Open a combined tunnel session

```bash
ssh -f -N \
  -L 3000:172.18.0.7:3000 \
  -L 3002:172.18.0.3:3000 \
  -L 3003:172.18.0.6:3000 \
  -L 8000:172.18.0.2:8000 \
  -L 8001:172.18.0.5:8001 \
  -L 9002:172.19.0.12:9000 \
  -L 5433:172.19.0.6:5432 \
  -L 5434:172.19.0.9:5432 \
  -L 6380:172.19.0.7:6379 \
  -L 7688:172.19.0.5:7687 \
  -L 8123:172.19.0.2:8123 \
  a20-prod
```

Then access:

- frontend: `http://localhost:3000`
- langfuse: `http://localhost:3002`
- grafana: `http://localhost:3003`
- backend: `http://localhost:8000`
- ai-worker: `http://localhost:8001`

## 4. Resolving Container IPs for Tunnels

Container IPs can change after recreation. Re-resolve before creating long-lived tunnels.

```bash
ssh a20-prod "docker inspect --format '{{.Name}} {{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' ai20k_frontend_prod ai20k_backend_prod ai20k_ai_worker_prod ai20k_langfuse_prod ai20k_grafana_prod ai20k_minio_prod ai20k_postgres_prod ai20k_redis_prod ai20k_neo4j_prod ai20k_langfuse_clickhouse_prod ai20k_langfuse_db_prod"
```

Also confirm listening ports inside a container when needed:

```bash
ssh a20-prod "docker exec ai20k_langfuse_prod sh -lc 'netstat -ltn'"
```

Important observation from this project:

- `langfuse-web` was listening on `172.18.0.3:3000`
- tunneling to `172.19.0.14:3000` failed because that interface was not listening

Always verify the actual listening interface before assuming all attached networks work.

## 5. Caddy and Cloudflare Caveat

The current Caddy config protects Grafana and Langfuse with:

```caddy
@allowed_ops remote_ip {$CADDY_OPS_ALLOWED_RANGES}
```

Because traffic passes through Cloudflare, direct browser access can still fail even after adding your own IP to `CADDY_OPS_ALLOWED_RANGES`, since Caddy may see the proxy IP instead of your client IP.

### Recommendation

For quick operator access:

- use SSH tunnels first
- prefer Cloudflare Access or another auth layer if browser access must remain public-facing
- avoid temporary public exposure changes unless truly necessary

## 6. Useful Verification Commands

Probe local tunnel endpoints:

```bash
curl -I http://127.0.0.1:3000
curl -I http://127.0.0.1:3002
curl -I http://127.0.0.1:3003
curl -I http://127.0.0.1:8000/api/ready
curl -I http://127.0.0.1:8001/readyz
```

Inspect Caddy logs:

```bash
ssh a20-prod "docker logs --tail 80 ai20k_caddy 2>&1"
```

Inspect Langfuse logs:

```bash
ssh a20-prod "docker logs --tail 120 ai20k_langfuse_prod 2>&1"
```

Inspect AI worker logs:

```bash
ssh a20-prod "docker logs --tail 80 ai20k_ai_worker_prod 2>&1"
```

## 7. Recommended Decision Order

When the user asks to access a production-only tool:

1. try SSH tunnel
2. verify localhost endpoint works
3. only then consider public-access changes
4. if public browser access is required, prefer authentication-based protection over IP allowlists behind Cloudflare

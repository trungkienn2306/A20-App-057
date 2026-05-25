#!/usr/bin/env bash
set -Eeuo pipefail

DEPLOY_HOST="${DEPLOY_HOST:-a20-prod}"
DEPLOY_ROOT="${DEPLOY_ROOT:-/opt/a20-app-057}"
ENV_FILE="${ENV_FILE:-.env.prod}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
REMOTE_RELEASE="${REMOTE_RELEASE:-current}"
PROJECT_NAME="${PROJECT_NAME:-a20-app-057}"

BUILD_SERVICES=(migration-runner backend ai-worker frontend)
PULL_SERVICES=(
  caddy
  postgres
  redis
  minio
  minio-bootstrap
  neo4j
  langfuse-db
  clickhouse
  langfuse-worker
  langfuse-web
  loki
  promtail
  grafana
)

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

sanitize_tag_part() {
  printf '%s' "$1" | tr '/:@' '---' | tr -cd '[:alnum:]_.-' | sed -E 's/^-+//; s/-+$//; s/^$/unknown/'
}

repo_root() {
  git rev-parse --show-toplevel
}

write_image_override() {
  local output_file="$1"
  local image_tag="$2"

  cat >"$output_file" <<EOF
services:
  migration-runner:
    image: ${PROJECT_NAME}/migration-runner:${image_tag}
  backend:
    image: ${PROJECT_NAME}/backend:${image_tag}
  ai-worker:
    image: ${PROJECT_NAME}/ai-worker:${image_tag}
  ai-worker-celery:
    image: ${PROJECT_NAME}/ai-worker:${image_tag}
  frontend:
    image: ${PROJECT_NAME}/frontend:${image_tag}
EOF
}

copy_runtime_file() {
  local source_path="$1"
  local target_root="$2"
  local target_path="$target_root/$source_path"

  mkdir -p "$(dirname "$target_path")"
  cp "$source_path" "$target_path"
}

require_command docker
require_command git
require_command gzip
require_command scp
require_command ssh
require_command tar

ROOT_DIR="$(repo_root)"
cd "$ROOT_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing env file: $ENV_FILE" >&2
  exit 1
fi

if [[ ! -f "$COMPOSE_FILE" ]]; then
  echo "Missing compose file: $COMPOSE_FILE" >&2
  exit 1
fi

if [[ ! "$DEPLOY_ROOT" =~ ^/[A-Za-z0-9._/-]+$ || "$DEPLOY_ROOT" =~ (^|/)\.\.(/|$) ]]; then
  echo "DEPLOY_ROOT must be a normalized absolute path containing only letters, numbers, dot, underscore, dash, and slash." >&2
  exit 1
fi

case "$DEPLOY_ROOT" in
  /opt/a20-app-057|/opt/a20-app-057/*) ;;
  *)
    echo "DEPLOY_ROOT must be /opt/a20-app-057 or a subdirectory under it." >&2
    exit 1
    ;;
esac

BRANCH_NAME="$(git rev-parse --abbrev-ref HEAD)"
SHORT_SHA="$(git rev-parse --short HEAD)"
if [[ "$BRANCH_NAME" == "HEAD" ]]; then
  BRANCH_NAME="detached"
fi

TAG_BRANCH="$(sanitize_tag_part "$BRANCH_NAME")"
IMAGE_TAG="${TAG_BRANCH}-${SHORT_SHA}"
RUN_ID="${TAG_BRANCH}-${SHORT_SHA}-$(date +%Y%m%d%H%M%S)-$$"
OVERRIDE_FILE="docker-compose.deploy-images.yml"
TMP_DIR="$(mktemp -d)"
REMOTE_TMP_DIR="/tmp/a20-app-057-${RUN_ID}"
RUNTIME_DIR="$TMP_DIR/runtime"
IMAGE_ARCHIVE="$TMP_DIR/images.tar.gz"
RUNTIME_ARCHIVE="$TMP_DIR/runtime.tar.gz"
IMAGE_NAMES=(
  "${PROJECT_NAME}/migration-runner:${IMAGE_TAG}"
  "${PROJECT_NAME}/backend:${IMAGE_TAG}"
  "${PROJECT_NAME}/ai-worker:${IMAGE_TAG}"
  "${PROJECT_NAME}/frontend:${IMAGE_TAG}"
)

cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

write_image_override "$TMP_DIR/$OVERRIDE_FILE" "$IMAGE_TAG"

echo "Deploying branch '$BRANCH_NAME' at $SHORT_SHA to $DEPLOY_HOST:$DEPLOY_ROOT/$REMOTE_RELEASE"
echo "Image tag: $IMAGE_TAG"

docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" -f "$TMP_DIR/$OVERRIDE_FILE" config --quiet

docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" -f "$TMP_DIR/$OVERRIDE_FILE" build "${BUILD_SERVICES[@]}"

docker save "${IMAGE_NAMES[@]}" | gzip >"$IMAGE_ARCHIVE"

mkdir -p "$RUNTIME_DIR"
copy_runtime_file "$COMPOSE_FILE" "$RUNTIME_DIR"
copy_runtime_file "$ENV_FILE" "$RUNTIME_DIR"
cp "$TMP_DIR/$OVERRIDE_FILE" "$RUNTIME_DIR/$OVERRIDE_FILE"
copy_runtime_file ops/caddy/Caddyfile "$RUNTIME_DIR"
copy_runtime_file ops/loki/loki.yml "$RUNTIME_DIR"
copy_runtime_file ops/promtail/promtail.yml "$RUNTIME_DIR"
mkdir -p "$RUNTIME_DIR/ops/grafana"
cp -R ops/grafana/provisioning "$RUNTIME_DIR/ops/grafana/provisioning"

tar -czf "$RUNTIME_ARCHIVE" -C "$RUNTIME_DIR" .

ssh "$DEPLOY_HOST" 'bash -s' -- "$DEPLOY_ROOT" "$REMOTE_RELEASE" "$REMOTE_TMP_DIR" <<'REMOTE_PREPARE'
set -Eeuo pipefail
deploy_root="$1"
remote_release="$2"
remote_tmp_dir="$3"
if [[ -d "$deploy_root" && -w "$deploy_root" ]]; then
  mkdir -p "$deploy_root/$remote_release"
else
  sudo mkdir -p "$deploy_root/$remote_release"
  sudo chown -R "$USER:$USER" "$deploy_root"
fi
rm -rf "$remote_tmp_dir"
mkdir -p "$remote_tmp_dir"
chmod 700 "$remote_tmp_dir"
REMOTE_PREPARE

scp "$RUNTIME_ARCHIVE" "$DEPLOY_HOST:$REMOTE_TMP_DIR/runtime.tar.gz"
scp "$IMAGE_ARCHIVE" "$DEPLOY_HOST:$REMOTE_TMP_DIR/images.tar.gz"

ssh "$DEPLOY_HOST" 'bash -s' -- "$DEPLOY_ROOT" "$REMOTE_RELEASE" "$REMOTE_TMP_DIR" "$ENV_FILE" "$COMPOSE_FILE" "$OVERRIDE_FILE" "${PULL_SERVICES[@]}" <<'REMOTE_DEPLOY'
set -Eeuo pipefail
deploy_root="$1"
remote_release="$2"
remote_tmp_dir="$3"
env_file="$4"
compose_file="$5"
override_file="$6"
shift 6
pull_services=("$@")
release_dir="$deploy_root/$remote_release"
cleanup_remote_tmp() {
  rm -rf "$remote_tmp_dir"
}
trap cleanup_remote_tmp EXIT

mkdir -p "$release_dir"
tar -xzf "$remote_tmp_dir/runtime.tar.gz" -C "$release_dir"
chmod 600 "$release_dir/$env_file"
gunzip -c "$remote_tmp_dir/images.tar.gz" | docker load
cd "$release_dir"
docker compose --env-file "$env_file" -f "$compose_file" -f "$override_file" pull "${pull_services[@]}"
docker compose --env-file "$env_file" -f "$compose_file" -f "$override_file" up -d --no-build
docker compose --env-file "$env_file" -f "$compose_file" -f "$override_file" ps
REMOTE_DEPLOY

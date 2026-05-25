#!/bin/sh
set -eu

MODE="${1:-dry-run}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WORK_DIR="${BACKUP_WORK_DIR:-/backup-work/$TIMESTAMP}"
ARCHIVE_PATH="${BACKUP_ARCHIVE_PATH:-/backup-work/ai20k-backup-$TIMESTAMP.tar.zst}"

case "$MODE" in
  dry-run|once)
    ;;
  *)
    printf '%s\n' "Usage: backup.sh [dry-run|once]" >&2
    exit 2
    ;;
esac

required_vars="BACKUP_TARGET BACKUP_ENCRYPTION_KEY_ID POSTGRES_HOST POSTGRES_DB LANGFUSE_POSTGRES_HOST LANGFUSE_POSTGRES_DB MINIO_ENDPOINT NEO4J_URI CLICKHOUSE_URL LOKI_URL"
for name in $required_vars; do
  eval "value=\${$name:-}"
  if [ -z "$value" ]; then
    printf '%s\n' "Missing required backup setting: $name" >&2
    exit 1
  fi
done

if [ "$MODE" = "once" ]; then
  secret_vars="PGUSER PGPASSWORD LANGFUSE_PGUSER LANGFUSE_PGPASSWORD RESTIC_PASSWORD"
  for name in $secret_vars; do
    eval "value=\${$name:-}"
    if [ -z "$value" ]; then
      printf '%s\n' "Missing required backup secret: $name" >&2
      exit 1
    fi
  done
fi

printf '%s\n' "Backup mode: $MODE"
printf '%s\n' "Backup target configured: yes"
printf '%s\n' "Encryption key configured: yes"
printf '%s\n' "Stores scheduled for backup:"
printf '%s\n' "- PostgreSQL database at $POSTGRES_HOST/$POSTGRES_DB"
printf '%s\n' "- Langfuse PostgreSQL database at $LANGFUSE_POSTGRES_HOST/$LANGFUSE_POSTGRES_DB"
printf '%s\n' "- MinIO objects at $MINIO_ENDPOINT"
printf '%s\n' "- Neo4j graph at $NEO4J_URI"
printf '%s\n' "- ClickHouse analytics at $CLICKHOUSE_URL"
printf '%s\n' "- Loki logs at $LOKI_URL"
printf '%s\n' "- Caddy and Grafana persisted configuration volumes"

if [ "$MODE" = "dry-run" ]; then
  printf '%s\n' "Dry-run complete; no backup data was written."
  exit 0
fi

rm -rf "$WORK_DIR"
mkdir -p "$WORK_DIR/databases" "$WORK_DIR/volumes"

pg_dump --host "$POSTGRES_HOST" --dbname "$POSTGRES_DB" --format=custom --file "$WORK_DIR/databases/postgres.dump"
PGHOST="$LANGFUSE_POSTGRES_HOST" PGDATABASE="$LANGFUSE_POSTGRES_DB" PGUSER="$LANGFUSE_PGUSER" PGPASSWORD="$LANGFUSE_PGPASSWORD" \
  pg_dump --format=custom --file "$WORK_DIR/databases/langfuse-postgres.dump"

tar -C /backup-input -cf "$WORK_DIR/volumes/object-graph-analytics-logs.tar" \
  minio-data \
  neo4j-data \
  clickhouse-data \
  clickhouse-logs \
  loki-data

tar -C /backup-input -cf "$WORK_DIR/volumes/caddy-grafana.tar" caddy-data caddy-config grafana-data
cat > "$WORK_DIR/backup-manifest.txt" <<EOF
created_at=$TIMESTAMP
postgres_db=$POSTGRES_DB
langfuse_postgres_db=$LANGFUSE_POSTGRES_DB
minio_endpoint=$MINIO_ENDPOINT
neo4j_uri=$NEO4J_URI
clickhouse_url=$CLICKHOUSE_URL
loki_url=$LOKI_URL
backup_encryption_key_id=$BACKUP_ENCRYPTION_KEY_ID
EOF

tar -C "$WORK_DIR" -cf - . | zstd -T0 -19 -o "$ARCHIVE_PATH"

export RESTIC_REPOSITORY="$BACKUP_TARGET"
restic snapshots >/dev/null 2>&1 || restic init >/dev/null
restic backup "$ARCHIVE_PATH" --tag ai20k --tag docker-compose-prod --tag "$TIMESTAMP"
restic forget --tag ai20k --keep-daily "${BACKUP_KEEP_DAILY:-7}" --keep-weekly "${BACKUP_KEEP_WEEKLY:-4}" --prune

rm -rf "$WORK_DIR" "$ARCHIVE_PATH"
printf '%s\n' "Backup completed and uploaded to encrypted off-host repository."

FROM alpine:3.21

RUN apk add --no-cache \
    ca-certificates \
    postgresql-client \
    restic \
    tar \
    zstd

COPY backup.sh /ops/backup/backup.sh
RUN chmod +x /ops/backup/backup.sh

ENTRYPOINT ["/bin/sh", "/ops/backup/backup.sh"]
CMD ["dry-run"]

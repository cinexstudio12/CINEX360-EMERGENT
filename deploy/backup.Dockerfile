# The "backup" service: PostgreSQL 17 tools (pg_dump, pg_restore) plus restic for encrypted off-site copies.
# restic's official image is multi-arch (arm64 for the Oracle Ampere server). Change the version in one place: here.
FROM restic/restic:0.19.1 AS restic

FROM postgres:17
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
# The postgres image has no CA certificates; restic needs them to talk HTTPS to the storage bucket
COPY --from=restic /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt

#!/bin/sh
# Runs in the "backup" container. Every night at 19:00 UTC (3am Singapore) it writes a compressed
# database dump and a photo archive to /backups (deploy/backups on the server), deletes local copies older
# than BACKUP_KEEP_DAYS, then sends an encrypted copy of the database dump and the photo library to the
# off-site bucket (restic; skipped while the OFFSITE_S3_* settings are blank). See DEPLOY.md.
#
#   sh /backup.sh            the nightly loop (the container's normal command)
#   sh /backup.sh now        back up now. Exit code 1: the local backup failed; 2: only the off-site copy failed
#   sh /backup.sh offsite    send the newest local dump and the photo library off-site now
#   sh /backup.sh snapshots  list the off-site copies
#   sh /backup.sh check      verify the off-site copies' structure (add "--read-data" to read every byte)
#   sh /backup.sh fetch [ID] download and decrypt off-site copy ID ("latest" by default) into
#                            /backups/offsite-restore; restore-offsite.sh uses this
set -eu

HOST_TAG=cinex360            # one series of snapshots, whatever the container's hostname is
RESTORE_DIR=/backups/offsite-restore

log() { echo "$(date -u '+%Y-%m-%d %H:%M:%S') backup: $*"; }
err() { echo "$(date -u '+%Y-%m-%d %H:%M:%S') backup: $*" >&2; }

dump() {
  stamp=$(date -u +%Y%m%d-%H%M)
  file="/backups/cinex360-$stamp.dump"
  pg_dump -h db -U cinex360 -d cinex360 -Fc -f "$file.tmp" || { rm -f "$file.tmp"; err "BACKUP FAILED: pg_dump"; return 1; }
  mv "$file.tmp" "$file" || return 1
  # Photo library (uploaded and AI images)
  if [ -d /media ]; then
    archive="/backups/cinex360-media-$stamp.tar.gz"
    tar -czf "$archive.tmp" -C /media . || { rm -f "$archive.tmp"; err "BACKUP FAILED: photo archive"; return 1; }
    mv "$archive.tmp" "$archive" || return 1
  fi
  find /backups -maxdepth 1 \( -name 'cinex360-*.dump' -o -name 'cinex360-media-*.tar.gz' \) \
    -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
  log "Backup written: $file"
}

# --- Off-site copies (restic: encrypted on this server before upload; any S3-compatible bucket) ---

offsite_configured() {
  [ -n "${OFFSITE_S3_ENDPOINT:-}" ] && [ -n "${OFFSITE_S3_BUCKET:-}" ] &&
    [ -n "${OFFSITE_S3_ACCESS_KEY_ID:-}" ] && [ -n "${OFFSITE_S3_SECRET_ACCESS_KEY:-}" ]
}

offsite_env() {
  if [ -z "${OFFSITE_BACKUP_PASSWORD:-}" ]; then
    err "OFF-SITE BACKUP FAILED: OFFSITE_BACKUP_PASSWORD is blank in deploy/.env"
    return 1
  fi
  endpoint="${OFFSITE_S3_ENDPOINT%/}"
  export RESTIC_REPOSITORY="s3:$endpoint/$OFFSITE_S3_BUCKET"
  export RESTIC_PASSWORD="$OFFSITE_BACKUP_PASSWORD"
  export AWS_ACCESS_KEY_ID="$OFFSITE_S3_ACCESS_KEY_ID"
  export AWS_SECRET_ACCESS_KEY="$OFFSITE_S3_SECRET_ACCESS_KEY"
  export AWS_DEFAULT_REGION="${OFFSITE_S3_REGION:-us-east-1}"
  export RESTIC_CACHE_DIR=/backups/.restic-cache
}

r() {  # restic with the settings Oracle's S3-compatible API needs (path-style bucket addresses, explicit region)
  restic -o s3.bucket-lookup=path -o s3.region="$AWS_DEFAULT_REGION" "$@"
}

offsite_ready() {  # check the settings and create the encrypted repository in the bucket on first use
  offsite_env || return 1
  rc=0
  out=$(r cat config 2>&1 >/dev/null) || rc=$?
  if [ "$rc" -eq 10 ]; then
    log "Off-site: no repository in bucket $OFFSITE_S3_BUCKET yet, creating it"
    r init || { err "OFF-SITE BACKUP FAILED: could not create the repository"; return 1; }
  elif [ "$rc" -ne 0 ]; then
    err "OFF-SITE BACKUP FAILED: cannot open the repository in bucket $OFFSITE_S3_BUCKET (wrong password or storage settings?)"
    err "$out"
    return 1
  fi
}

offsite() {
  if ! offsite_configured; then
    log "Off-site copy skipped: OFFSITE_S3_* settings are blank (local backups only)"
    return 0
  fi
  latest=$(ls -1t /backups/cinex360-[0-9]*.dump 2>/dev/null | head -n 1)
  if [ -z "$latest" ]; then
    err "OFF-SITE BACKUP FAILED: no local dump in /backups to send"
    return 1
  fi
  offsite_ready || return 1
  r unlock >/dev/null 2>&1 || true   # clears locks left by a run that was killed; live locks are kept
  paths="$latest"
  [ -d /media ] && paths="$paths /media"
  log "Off-site: uploading $latest${paths#"$latest"}"
  # shellcheck disable=SC2086
  r backup --quiet --host "$HOST_TAG" --tag nightly $paths ||
    { err "OFF-SITE BACKUP FAILED: upload of $latest did not complete"; return 1; }
  r forget --quiet --host "$HOST_TAG" --tag nightly --group-by host,tags \
    --keep-daily "${OFFSITE_KEEP_DAILY:-30}" --keep-monthly "${OFFSITE_KEEP_MONTHLY:-12}" --prune ||
    { err "OFF-SITE BACKUP FAILED: uploaded, but removing old copies failed"; return 1; }
  log "Off-site copy done: $latest (keeping ${OFFSITE_KEEP_DAILY:-30} daily + ${OFFSITE_KEEP_MONTHLY:-12} monthly)"
}

fetch() {
  offsite_configured || { err "OFFSITE_S3_* settings are blank in deploy/.env"; return 1; }
  offsite_ready || return 1
  rm -rf "$RESTORE_DIR" && mkdir -p "$RESTORE_DIR"
  log "Downloading and decrypting off-site copy ${1:-latest} into $RESTORE_DIR"
  r restore "${1:-latest}" --host "$HOST_TAG" --target "$RESTORE_DIR" || { err "Download failed"; return 1; }
  found=$(find "$RESTORE_DIR" -name 'cinex360-[0-9]*.dump' | head -n 1)
  [ -n "$found" ] || { err "No database dump in that copy"; return 1; }
  echo "DUMP=$found"
  [ -d "$RESTORE_DIR/media" ] && echo "MEDIA=$RESTORE_DIR/media"
  return 0
}

case "${1:-}" in
  now)
    dump || exit 1
    offsite || exit 2
    exit 0 ;;
  offsite)   offsite; exit $? ;;
  snapshots) offsite_configured || { err "OFFSITE_S3_* settings are blank"; exit 1; }
             offsite_env && r snapshots --host "$HOST_TAG"; exit $? ;;
  check)     offsite_configured || { err "OFFSITE_S3_* settings are blank"; exit 1; }
             shift; offsite_env && r check "$@"; exit $? ;;
  fetch)     fetch "${2:-latest}"; exit $? ;;
  "")        ;;
  *)         err "unknown command: $1"; exit 64 ;;
esac

while true; do
  now=$(date -u +%s)
  next=$(date -u -d "today 19:00" +%s)
  [ "$now" -ge "$next" ] && next=$(date -u -d "tomorrow 19:00" +%s)
  sleep $((next - now))
  if dump; then
    offsite || true   # logged inside; tonight's local backup is safe and tomorrow's run goes ahead
  else
    err "Backup failed; no off-site copy tonight"
  fi
done

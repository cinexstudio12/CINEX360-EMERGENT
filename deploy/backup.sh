#!/bin/sh
# Runs in the "backup" container. Every night at 19:00 UTC (3am Singapore) it writes a compressed
# database dump to /backups (deploy/backups on the server) and deletes dumps older than BACKUP_KEEP_DAYS.
# Run one now:   docker compose -f docker-compose.prod.yml exec backup sh /backup.sh now
# Restore:       see DEPLOY.md
set -eu

dump() {
  file="/backups/cinex360-$(date -u +%Y%m%d-%H%M).dump"
  pg_dump -h db -U cinex360 -d cinex360 -Fc -f "$file.tmp"
  mv "$file.tmp" "$file"
  # Photo library (uploaded and AI images)
  if [ -d /media ]; then
    archive="/backups/cinex360-media-$(date -u +%Y%m%d-%H%M).tar.gz"
    tar -czf "$archive.tmp" -C /media .
    mv "$archive.tmp" "$archive"
  fi
  find /backups \( -name 'cinex360-*.dump' -o -name 'cinex360-media-*.tar.gz' \) -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
  echo "Backup written: $file"
}

if [ "${1:-}" = "now" ]; then
  dump
  exit 0
fi

while true; do
  now=$(date -u +%s)
  next=$(date -u -d "today 19:00" +%s)
  [ "$now" -ge "$next" ] && next=$(date -u -d "tomorrow 19:00" +%s)
  sleep $((next - now))
  dump || echo "Backup failed" >&2
done

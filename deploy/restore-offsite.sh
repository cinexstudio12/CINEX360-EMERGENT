#!/usr/bin/env bash
# Restore the database and photos from an encrypted off-site copy (on the server, in /opt/cinex360/deploy).
#
#   ./restore-offsite.sh list              list the off-site copies (ID, date)
#   ./restore-offsite.sh latest            restore the newest copy (asks before replacing anything)
#   ./restore-offsite.sh <ID> [--yes]      restore a chosen copy; --yes skips the question
#
# Needs the db and backup services running and the same OFFSITE_* settings (including OFFSITE_BACKUP_PASSWORD)
# as the server that made the copies. It downloads and decrypts into deploy/backups/offsite-restore, stops api and
# jobs, replaces the database, copies the photos back into the photo library (adding/overwriting, not deleting),
# and starts api and jobs again.
set -euo pipefail
cd "$(dirname "$0")"
DOCKER="${DOCKER:-sudo docker}"
read -r -a DOCKER_CMD <<< "$DOCKER"
export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
PROJECT="${COMPOSE_PROJECT_NAME:-cinex360}"
COMPOSE=("${DOCKER_CMD[@]}" compose -p "$PROJECT")

what="${1:?Usage: ./restore-offsite.sh list | latest | <snapshot-id> [--yes]}"
if [ "$what" = "list" ]; then
  exec "${COMPOSE[@]}" exec -T backup sh /backup.sh snapshots
fi

echo "== Downloading and decrypting off-site copy: $what"
out=$("${COMPOSE[@]}" exec -T backup sh /backup.sh fetch "$what")
echo "$out"
dump=$(echo "$out" | sed -n 's/^DUMP=//p' | tr -d '\r')
media=$(echo "$out" | sed -n 's/^MEDIA=//p' | tr -d '\r')
[ -n "$dump" ] || { echo "!! No database dump found in that copy"; exit 1; }

if [ "${2:-}" != "--yes" ]; then
  read -r -p "Replace the live database (and add the photos) with $(basename "$dump")? Type yes: " answer
  [ "$answer" = "yes" ] || { echo "Cancelled. The decrypted copy is in deploy/backups/offsite-restore."; exit 1; }
fi

echo "== Stopping api and jobs"
"${COMPOSE[@]}" stop api jobs 2>/dev/null || true

echo "== Restoring the database from $(basename "$dump")"
"${COMPOSE[@]}" exec -T backup sh -c "
  set -e
  dropdb -h db -U cinex360 --force --if-exists cinex360
  createdb -h db -U cinex360 cinex360
  pg_restore -h db -U cinex360 -d cinex360 --no-owner --exit-on-error '$dump'
"

if [ -n "$media" ]; then
  echo "== Copying the photos back into the photo library"
  backup_cid=$("${COMPOSE[@]}" ps -q backup)
  image=$("${DOCKER_CMD[@]}" inspect --format '{{.Config.Image}}' "$backup_cid")
  "${DOCKER_CMD[@]}" run --rm --volumes-from "$backup_cid" -v "${PROJECT}_media:/target" --entrypoint sh "$image" \
    -c "cp -a '$media'/. /target/"
fi

echo "== Starting api and jobs"
"${COMPOSE[@]}" start api jobs 2>/dev/null || true
echo "== Restored $(basename "$dump"). Check the app, then delete deploy/backups/offsite-restore."

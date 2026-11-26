#!/usr/bin/env bash
# End-to-end test of the encrypted off-site backups, with Docker on this PC (Git Bash or Linux):
# starts db + backup from docker-compose.prod.yml plus a throwaway S3-compatible store (rclone serve s3), then
#   1. with blank storage settings the off-site step is skipped and the local backup still works
#   2. backup.sh now uploads; the stored objects are encrypted (no pg_dump header, no readable rows or photo)
#   3. a wrong password makes the off-site step fail clearly (exit code 2) while the local backup succeeds
#   4. retention keeps one copy per day
#   5. restore-offsite.sh downloads, decrypts and restores into a fresh database; row count and photo checked
# Everything runs under the compose project "cinex360-offsitetest" and is removed at the end.
#
#   deploy/test-offsite-backup.sh
set -euo pipefail
cd "$(dirname "$0")"
export MSYS_NO_PATHCONV=1   # Git Bash: don't rewrite /paths in docker arguments

RCLONE_IMAGE=rclone/rclone:1.73.1
export COMPOSE_PROJECT_NAME=cinex360-offsitetest
P=$COMPOSE_PROJECT_NAME
work=$(mktemp -d)
host_path() { if command -v cygpath >/dev/null; then cygpath -m "$1"; else echo "$1"; fi; }
WORK=$(host_path "$work")
mkdir -p "$work/backups"

cat > "$work/test.env" <<EOF
POSTGRES_PASSWORD=test-db-password
OFFSITE_S3_ENDPOINT=http://s3:9000
OFFSITE_S3_REGION=us-east-1
OFFSITE_S3_BUCKET=cinex360-backups
OFFSITE_S3_ACCESS_KEY_ID=testkey
OFFSITE_S3_SECRET_ACCESS_KEY=testsecret
OFFSITE_BACKUP_PASSWORD=$(openssl rand -hex 32)
EOF
# compose reads these for ${...} in the compose file
set -a; . "$work/test.env"; set +a
export ENV_FILE="$WORK/test.env"

cat > "$work/override.yml" <<EOF
services:
  backup:
    volumes:
      - $WORK/backups:/backups
  s3:
    image: $RCLONE_IMAGE
    command: ["serve", "s3", "/data", "--addr", ":9000", "--auth-key", "testkey,testsecret"]
    volumes:
      - s3data:/data
volumes:
  s3data:
EOF
export COMPOSE_PATH_SEPARATOR=";"
export COMPOSE_FILE="docker-compose.prod.yml;$WORK/override.yml"
export DOCKER=docker
C=(docker compose)

cleanup() {
  "${C[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "OK: $*"; }
psql_db() { "${C[@]}" exec -T db psql -U cinex360 -d cinex360 -tAc "$1" | tr -d '\r'; }
count_rows() { psql_db "SELECT count(*) FROM diners"; }

echo "== Building and starting db, backup and a throwaway S3 store"
"${C[@]}" up -d --build --wait db backup s3 >/dev/null
docker run --rm -v "${P}_s3data:/data" "$RCLONE_IMAGE" mkdir /data/cinex360-backups

echo "== Sample data: 1234 diners and one photo"
psql_db "CREATE TABLE diners (id serial PRIMARY KEY, name text, phone text);
         INSERT INTO diners (name, phone) SELECT 'SecretDiner' || g, '+65 9' || lpad(g::text, 7, '0') FROM generate_series(1, 1234) g;" >/dev/null
docker run --rm -v "${P}_media:/m" --entrypoint sh "$RCLONE_IMAGE" -c 'echo PHOTO-PLAINTEXT-MARKER > /m/photo.jpg'

echo "== 1. Blank storage settings: off-site step skipped, local backup still made"
out=$("${C[@]}" exec -T -e OFFSITE_S3_BUCKET= backup sh /backup.sh now 2>&1) || fail "backup with blank settings: $out"
echo "$out" | grep -q "Off-site copy skipped" || fail "no skip message: $out"
ls "$work"/backups/cinex360-*.dump >/dev/null || fail "no local dump"
ok "skipped with a clear log line; local dump written"

echo "== 2. Upload"
"${C[@]}" exec -T backup sh /backup.sh now || fail "backup.sh now failed"
raw="$work/raw"; mkdir -p "$raw"
docker run --rm -v "${P}_s3data:/data:ro" -v "$WORK/raw:/raw" --entrypoint sh "$RCLONE_IMAGE" -c 'cp -r /data/. /raw/'
nobj=$(find "$raw/cinex360-backups" -type f | wc -l)
[ "$nobj" -gt 0 ] || fail "nothing in the bucket"
if grep -rlaE "PGDMP|SecretDiner|PHOTO-PLAINTEXT-MARKER|ustar" "$raw" >/dev/null; then
  fail "plaintext found in the bucket: $(grep -rlaE 'PGDMP|SecretDiner|PHOTO-PLAINTEXT-MARKER|ustar' "$raw")"
fi
if find "$raw/cinex360-backups" -type f -name 'cinex360-*' | grep -q .; then fail "backup file names visible in the bucket"; fi
ok "$nobj objects in the bucket, none readable as pg_dump/tar/rows/photo, no file names visible"

echo "== 3. Wrong password: off-site fails clearly, exit code 2, local backup still made"
before=$(ls "$work"/backups/cinex360-*.dump | wc -l)
sleep 61   # dump file names are per minute
rc=0; out=$("${C[@]}" exec -T -e OFFSITE_BACKUP_PASSWORD=wrong backup sh /backup.sh now 2>&1) || rc=$?
[ "$rc" -eq 2 ] || fail "expected exit code 2, got $rc: $out"
echo "$out" | grep -q "OFF-SITE BACKUP FAILED" || fail "no failure message: $out"
after=$(ls "$work"/backups/cinex360-*.dump | wc -l)
[ "$after" -gt "$before" ] || fail "local dump not written when off-site failed"
[ -n "$("${C[@]}" ps -q --status running backup)" ] || fail "backup service stopped"
ok "exit code 2, 'OFF-SITE BACKUP FAILED' logged, local dump written, nightly service still running"

echo "== 4. Two more uploads the same day (more rows): retention keeps one copy per day"
# (restic also keeps the very first copy until the 30 daily slots are full, so: first + newest = 2)
"${C[@]}" exec -T backup sh /backup.sh now || fail "second backup failed"
sleep 61
psql_db "INSERT INTO diners (name, phone) SELECT 'SecretDiner' || g, 'x' FROM generate_series(1235, 1300) g" >/dev/null
"${C[@]}" exec -T backup sh /backup.sh now || fail "third backup failed"
snaps=$("${C[@]}" exec -T backup sh /backup.sh snapshots)
echo "$snaps"
n=$(echo "$snaps" | grep -c "nightly" || true)
[ "$n" -eq 2 ] || fail "expected 2 snapshots (first + newest) after three same-day runs, got $n"
"${C[@]}" exec -T backup sh /backup.sh check >/dev/null || fail "restic check failed"
ok "the middle same-day copy was removed; repository check passed"

echo "== 5. Lose the data, then restore the latest off-site copy"
psql_db "DROP TABLE diners" >/dev/null
docker run --rm -v "${P}_media:/m" --entrypoint sh "$RCLONE_IMAGE" -c 'rm -f /m/photo.jpg'
rm -f "$work"/backups/cinex360-*   # the local copies are gone too
./restore-offsite.sh latest --yes
[ "$(count_rows)" = "1300" ] || fail "row count after restore: $(count_rows), expected 1300"
photo=$(docker run --rm -v "${P}_media:/m" --entrypoint cat "$RCLONE_IMAGE" /m/photo.jpg | tr -d '\r')
[ "$photo" = "PHOTO-PLAINTEXT-MARKER" ] || fail "photo not restored"
ok "restored into a fresh database: 1300 diners; photo back in the library"

echo
echo "ALL OFF-SITE BACKUP TESTS PASSED"

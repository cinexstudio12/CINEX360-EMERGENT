#!/usr/bin/env bash
# Runs on the server for every deploy (deploy.sh and the GitHub "Deploy" workflow call it), after the new code
# has been copied into /opt/cinex360:
#   1. settings: create or update deploy/.env (init-env.sh)
#   2. back up the database and photos (skipped on the very first deploy)
#   3. keep the running images as :previous, build the new ones, start them (migrations run first)
#   4. check /api/health; if it fails, go back to the previous images and exit with an error
# A failed deploy leaves the database as the migrations left it: the backup from step 2 is the way back
# (DEPLOY.md, "Restore a backup").
set -euo pipefail
cd "$(dirname "$0")"
COMPOSE=(sudo docker compose -f docker-compose.prod.yml)
IMAGES=(cinex360-api cinex360-web)

./init-env.sh

if [ -n "$("${COMPOSE[@]}" ps -q --status running backup 2>/dev/null)" ]; then
  echo "== Backing up before the deploy"
  rc=0
  "${COMPOSE[@]}" exec -T backup sh /backup.sh now || rc=$?
  if [ "$rc" -eq 2 ]; then
    echo "!! Local backup done, but the off-site copy failed (see above). Deploying anyway."
  elif [ "$rc" -ne 0 ]; then
    echo "!! The pre-deploy backup failed: not deploying."
    exit 1
  fi
else
  echo "== No running backup service yet (first deploy): skipping the pre-deploy backup"
fi

had_previous=false
for img in "${IMAGES[@]}"; do
  if sudo docker image inspect "$img:latest" >/dev/null 2>&1; then
    sudo docker tag "$img:latest" "$img:previous"
    had_previous=true
  fi
done

healthy() {
  for _ in $(seq 1 30); do
    if "${COMPOSE[@]}" exec -T api python -c \
        "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=5)" >/dev/null 2>&1; then
      return 0
    fi
    sleep 5
  done
  return 1
}

rollback() {
  echo "!! The new version failed. Going back to the previous one."
  "${COMPOSE[@]}" logs --tail=80 migrate api || true
  if [ "$had_previous" = true ]; then
    for img in "${IMAGES[@]}"; do
      sudo docker image inspect "$img:previous" >/dev/null 2>&1 && sudo docker tag "$img:previous" "$img:latest"
    done
    "${COMPOSE[@]}" up -d --no-build --remove-orphans || true
    healthy && echo "Previous version is running again." || echo "!! The previous version isn't healthy either: check the logs."
  fi
  exit 1
}

echo "== Building (the first build takes several minutes)"
"${COMPOSE[@]}" build
echo "== Starting (database migrations run first)"
"${COMPOSE[@]}" up -d --remove-orphans || rollback
healthy || rollback

sudo docker image prune -f >/dev/null
"${COMPOSE[@]}" ps
echo "== Deployed and healthy"

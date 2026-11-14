#!/usr/bin/env bash
# Deploy Cinex360 from this PC to the server (run in Git Bash from the repo root).
#
#   deploy/deploy.sh <server-ip> --setup   first time: prepares the server, then deploys
#   deploy/deploy.sh <server-ip>           every later deploy
#
# Copies the code (not node_modules, .venv or any .env file), uploads backend/.env.production as secrets
# if it exists, then rebuilds and restarts the containers on the server. Database migrations run on start.
set -euo pipefail

HOST="${1:?Usage: deploy/deploy.sh <server-ip> [--setup]}"
KEY="${DEPLOY_KEY:-$HOME/.ssh/cinex360_deploy}"
USER_NAME="${DEPLOY_USER:-ubuntu}"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=accept-new "$USER_NAME@$HOST")
cd "$(dirname "$0")/.."

if [ "${2:-}" = "--setup" ]; then
  "${SSH[@]}" "bash -s" < deploy/server-setup.sh
fi

echo "== Copying code"
tar -czf - \
  --exclude=node_modules --exclude=.venv --exclude=build --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude='.env' --exclude='.env.*' --exclude='*.env' --exclude=deploy/backups \
  backend frontend deploy \
  | "${SSH[@]}" "mkdir -p /opt/cinex360 && tar -xzf - -C /opt/cinex360 && chmod +x /opt/cinex360/deploy/*.sh"

if [ -f backend/.env.production ]; then
  echo "== Uploading secrets from backend/.env.production"
  "${SSH[@]}" "umask 077 && cat > /opt/cinex360/deploy/secrets.env" < backend/.env.production
fi

echo "== Building and starting (the first build takes several minutes)"
"${SSH[@]}" "cd /opt/cinex360/deploy && ./init-env.sh && \
  sudo docker compose -f docker-compose.prod.yml up -d --build --remove-orphans && \
  sudo docker image prune -f >/dev/null && \
  sudo docker compose -f docker-compose.prod.yml ps"

echo "== Done. Check https://$(grep -m1 '^SITE_DOMAIN=' deploy/env.template | cut -d= -f2)/api/health"

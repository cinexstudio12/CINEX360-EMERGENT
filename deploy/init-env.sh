#!/usr/bin/env bash
# Runs on the server before each deploy (deploy.sh calls it).
#  - First time: creates deploy/.env from env.template, with new random secrets for every GENERATE value.
#  - Every time: applies secrets.env if deploy.sh uploaded one (copied from backend/.env.production on your PC),
#    then deletes it. RESEND_API_KEY there becomes SMTP_PASSWORD.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  while IFS= read -r line; do
    if [[ "$line" == *=GENERATE ]]; then
      echo "${line%=GENERATE}=$(openssl rand -hex 32)"
    else
      echo "$line"
    fi
  done < env.template > .env
  chmod 600 .env
  echo "Created deploy/.env with new secrets"
fi

# Settings added to env.template after .env was first created: generate any missing secrets
while IFS= read -r line; do
  if [[ "$line" == *=GENERATE ]]; then
    key="${line%=GENERATE}"
    if ! grep -q "^${key}=" .env; then
      echo "${key}=$(openssl rand -hex 32)" >> .env
      echo "Added a new $key to deploy/.env"
    fi
  fi
done < env.template

set_value() {  # set_value KEY VALUE: replace the line for KEY in .env, or add it
  local key="$1" value="$2" tmp
  tmp=$(mktemp)
  awk -v k="$key" -v v="$value" 'BEGIN{done=0} index($0, k"=")==1 {print k"="v; done=1; next} {print} END{if(!done) print k"="v}' .env > "$tmp"
  cat "$tmp" > .env && rm -f "$tmp"
}

if [ -f secrets.env ]; then
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    [[ -z "$line" || "$line" == \#* || "$line" != *=* ]] && continue
    key="${line%%=*}"; value="${line#*=}"
    key="$(echo "$key" | xargs)"
    [ -z "$value" ] && continue
    [ "$key" = "RESEND_API_KEY" ] && key="SMTP_PASSWORD"
    set_value "$key" "$value"
    echo "Set $key"
  done < secrets.env
  rm -f secrets.env
fi

mkdir -p backups

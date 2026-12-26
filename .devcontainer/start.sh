#!/bin/bash
# Codespace hər açılanda sistemi işə salır və dəvət linkini DEVET-LINKI.txt faylına yazır.
set -e
cd "$(dirname "$0")/.."
[ -s .password ] || (python3 -c "import secrets; print(secrets.token_hex(12))" > .password; chmod 600 .password)
PASSWORD=$(cat .password)
APP_PASSWORD="$PASSWORD" HF_HOME="$PWD/.models" HF_HUB_DISABLE_XET=1 \
  setsid nohup python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > server.log 2>&1 < /dev/null &
URL="https://${CODESPACE_NAME:-localhost}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
echo "$URL/?key=$PASSWORD" > DEVET-LINKI.txt
# linki başqa telefondan açmaq üçün port "Public" olmalıdır
for i in 1 2 3 4 5; do
  sleep 3
  gh codespace ports visibility 8000:public -c "$CODESPACE_NAME" >/dev/null 2>&1 && break
done || true

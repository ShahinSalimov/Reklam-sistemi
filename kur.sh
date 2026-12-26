#!/bin/bash
# Codespaces-də bir əmrlə quraşdırma: bash kur.sh
cd "$(dirname "$0")"
echo "1/3 Lazımi proqramlar quraşdırılır (bir neçə dəqiqə)..."
command -v ffmpeg >/dev/null || { sudo apt-get update -qq; sudo apt-get install -y -qq --no-install-recommends ffmpeg fonts-dejavu-core >/dev/null; }
pip install -q -r requirements.txt || { echo "XƏTA: kitabxanalar quraşdırılmadı. Bu ekranın screenshot-unu göndərin."; exit 1; }
echo "2/3 Sistem işə salınır..."
pkill -f "uvicorn app.main:app" 2>/dev/null; sleep 1
bash .devcontainer/start.sh
echo "3/3 Yoxlanılır..."
if [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/manifest.json)" != 200 ]; then
  echo "XƏTA: sistem açılmadı. Bu yazıların screenshot-unu göndərin:"; tail -15 server.log; exit 1
fi
gh codespace ports visibility 8000:public -c "$CODESPACE_NAME" >/dev/null 2>&1 \
  && echo "Port açıqdır." || echo "DİQQƏT: PORTS bölməsində 8000 üçün Visibility = Public seçin."
echo; echo "HAZIRDIR. Aşağıdakı linki açın (heç kimə screenshot kimi göndərməyin):"; cat DEVET-LINKI.txt

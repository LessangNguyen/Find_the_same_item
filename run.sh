#!/usr/bin/env bash
# Chạy web một lệnh: ./run.sh   (PORT=8000 mặc định)
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
PY=".venv/bin/python"

if [ ! -d .venv ]; then
  echo "Tạo virtualenv..."
  python3 -m venv .venv
  $PY -m pip install -U pip
  .venv/bin/pip install -r requirements.txt
fi
if [ ! -f frontend/dist/index.html ]; then
  (cd frontend && npm install && npm run build)
fi
echo "Mở http://localhost:$PORT"
exec $PY -m uvicorn backend.app.main:get_app --factory --host 127.0.0.1 --port "$PORT"

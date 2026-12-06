#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "[1/2] Membuat virtual environment (.venv) dan install dependency..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

echo "[2/2] Menjalankan server di http://127.0.0.1:8000 ..."
(sleep 2 && (xdg-open "http://127.0.0.1:8000" 2>/dev/null || open "http://127.0.0.1:8000" 2>/dev/null || true)) &
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

LOCAL_ADB_DIR="$(pwd)/tools/platform-tools"
if [ -x "${LOCAL_ADB_DIR}/adb" ]; then
  export PATH="${LOCAL_ADB_DIR}:${PATH}"
fi

if ! command -v adb >/dev/null 2>&1; then
  echo "[1/3] ADB belum ditemukan. Mengunduh Android Platform Tools resmi..."
  mkdir -p tools
  OS_NAME="$(uname -s)"
  if [ "$OS_NAME" = "Darwin" ]; then
    URL="https://dl.google.com/android/repository/platform-tools-latest-darwin.zip"
  else
    URL="https://dl.google.com/android/repository/platform-tools-latest-linux.zip"
  fi
  curl -fsSL "$URL" -o tools/platform-tools.zip
  unzip -qo tools/platform-tools.zip -d tools
  rm -f tools/platform-tools.zip
  export PATH="${LOCAL_ADB_DIR}:${PATH}"
fi

if [ ! -d ".venv" ]; then
  echo "[2/3] Membuat virtual environment (.venv) dan install dependency..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

echo "[3/3] Menjalankan server di http://127.0.0.1:8000 ..."
(sleep 2 && (xdg-open "http://127.0.0.1:8000" 2>/dev/null || open "http://127.0.0.1:8000" 2>/dev/null || true)) &
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

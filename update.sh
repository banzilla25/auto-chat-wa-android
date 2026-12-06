#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ -d ".git" ]; then
  echo "[1/2] Repo Git terdeteksi. Menarik update terbaru..."
  git pull --ff-only
else
  echo "[1/2] Mengunduh versi terbaru dari GitHub (data lokal tetap aman)..."
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "$TMP_DIR"' EXIT
  curl -fsSL "https://github.com/banzilla25/auto-chat-wa-android/archive/refs/heads/main.zip" -o "$TMP_DIR/main.zip"
  unzip -qo "$TMP_DIR/main.zip" -d "$TMP_DIR"
  SRC_DIR="$TMP_DIR/auto-chat-wa-android-main"
  for item in "$SRC_DIR"/* "$SRC_DIR"/.[!.]*; do
    [ -e "$item" ] || continue
    base="$(basename "$item")"
    case "$base" in
      data|.venv|tools) continue ;;
    esac
    cp -rf "$item" ./
  done
fi

if [ -x ".venv/bin/pip" ]; then
  echo "[2/2] Memperbarui dependency Python di .venv..."
  .venv/bin/pip install --quiet -r requirements.txt
fi

echo "[SELESAI] Aplikasi berhasil di-update! Folder data/ tetap aman."

#!/bin/zsh

set -euo pipefail

HOST_NAME="${HOST_NAME:-127.0.0.1}"
PORT="${PORT:-8765}"
DATABASE="${DATABASE:-}"
MEDIAPIPE_ASSETS="${MEDIAPIPE_ASSETS:-cdn}"
NO_BROWSER="${NO_BROWSER:-0}"

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [[ -z "$DATABASE" ]]; then
  DATABASE="$ROOT/data/gesture_data.sqlite"
elif [[ "$DATABASE" != /* ]]; then
  DATABASE="$ROOT/$DATABASE"
fi

export UV_CACHE_DIR="${UV_CACHE_DIR:-.uv-cache}"
mkdir -p data runs "$UV_CACHE_DIR"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv was not found on PATH."
  echo "Install uv first, then run this script again."
  exit 1
fi

URL="http://${HOST_NAME}:${PORT}"

echo "Gesture Dataset Manager"
echo "Root: $ROOT"
echo "Database: $DATABASE"
echo "Frontend: admin + collect"
echo "MediaPipe assets: $MEDIAPIPE_ASSETS"
echo "URL: $URL"
echo
echo "Keep this terminal open while using the web UI."
echo "Press Ctrl+C here to stop the server."
echo

if [[ "$NO_BROWSER" != "1" ]] && command -v open >/dev/null 2>&1; then
  (
    sleep 2
    open "$URL" >/dev/null 2>&1 || true
  ) &
fi

uv run python -m gesture_eval.web serve \
  --db "$DATABASE" \
  --host "$HOST_NAME" \
  --port "$PORT" \
  --mediapipe-assets "$MEDIAPIPE_ASSETS"

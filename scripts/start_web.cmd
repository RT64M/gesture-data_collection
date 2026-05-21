@echo off
setlocal
cd /d "%~dp0.."
set "UV_CACHE_DIR=.uv-cache"

echo Starting Gesture Dataset Manager...
echo.
echo Keep this window open while using the web UI.
echo Press Ctrl+C in this window to stop the server.
echo.
echo URL: http://127.0.0.1:8765
echo.

start "" "http://127.0.0.1:8765"
uv run python -m gesture_eval.web serve --db data/gesture_data.sqlite --host 127.0.0.1 --port 8765

echo.
echo Server stopped.
pause

#!/bin/sh
# Start Pron Helper on http://localhost:8765
cd "$(dirname "$0")"
# The web app is built from frontend/ (Svelte). Build it once if it is missing.
if [ ! -f frontend/dist/index.html ]; then
  command -v npm >/dev/null 2>&1 || { echo "npm is needed to build frontend/." >&2; exit 1; }
  (cd frontend && { [ -d node_modules ] || npm install; } && npm run build) || { echo "Could not build frontend/." >&2; exit 1; }
fi
exec .venv/bin/uvicorn server.app:app --host 127.0.0.1 --port "${PORT:-8765}"

#!/usr/bin/env bash
# Fahad0xFinder local launcher — starts the backend (FastAPI) and frontend (Vite).
set -e

cd "$(dirname "$0")"

# ---- Locate Python ----
if [ -d ".venv" ]; then
  PY=".venv/bin/python"
  PIP=".venv/bin/pip"
else
  PY="python3"
  PIP="python3 -m pip"
fi

# ---- First-time backend dependency check ----
if ! "$PY" -c "import fastapi, uvicorn, httpx, yaml, bs4" 2>/dev/null; then
  echo "[!] Missing Python dependencies. Installing into .venv..."
  python3 -m venv .venv
  PY=".venv/bin/python"
  PIP=".venv/bin/pip"
  "$PIP" install --upgrade pip >/dev/null
  "$PIP" install -r requirements.txt
fi

# ---- First-time frontend dependency check ----
if [ ! -d "frontend/node_modules" ]; then
  echo "[!] Installing frontend dependencies..."
  (cd frontend && npm install --include=dev)
fi

# ---- Env ----
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "[!] Created .env from .env.example — add your Discord webhook there."
fi

# ---- Start backend ----
HOST="$("$PY" -c 'import os; print(os.environ.get("HOST", "127.0.0.1"))')"
PORT="$("$PY" -c 'import os; print(os.environ.get("PORT", "8000"))')"

echo "[+] Starting backend on http://${HOST}:${PORT} ..."
"$PY" -m uvicorn fahad0xfinder.api:app --host "$HOST" --port "$PORT" &
BACKEND_PID=$!

cleanup() {
  echo ""
  echo "[!] Shutting down..."
  kill "$BACKEND_PID" 2>/dev/null
  if [ -n "$FRONTEND_PID" ]; then kill "$FRONTEND_PID" 2>/dev/null; fi
  exit 0
}
trap cleanup INT TERM

# ---- Start frontend (Vite dev server) ----
echo "[+] Starting frontend on http://127.0.0.1:3000 ..."
(cd frontend && npm run dev) &
FRONTEND_PID=$!

echo ""
echo "=============================================="
echo "  Fahad0xFinder dashboard:  http://localhost:3000"
echo "  Backend API:         http://localhost:${PORT}/api"
echo "  (press Ctrl+C to stop)"
echo "=============================================="
echo ""

wait

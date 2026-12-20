#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$ROOT/backend/.venv/bin/python"

if [ ! -x "$PY" ]; then
  python3 -m venv "$ROOT/backend/.venv"
fi

if ! "$PY" -c "import fastapi, docx, zxingcpp, typst, pint, cv2, sympy, qrcode, openpyxl, ortools" 2>/dev/null; then
  "$PY" -m pip install -r "$ROOT/backend/requirements.txt"
fi

if [ ! -x "$ROOT/frontend/node_modules/.bin/vite" ]; then
  npm --prefix "$ROOT/frontend" ci
fi

port_open() {
  python3 - "$1" <<'PY'
import socket, sys
s = socket.socket()
s.settimeout(0.3)
try:
    s.connect(("127.0.0.1", int(sys.argv[1])))
    sys.exit(0)
except OSError:
    sys.exit(1)
finally:
    s.close()
PY
}

# Only the local dev launcher opts into demo mode when no backend/.env exists.
if [ -z "${APP_ENV:-}" ] && [ ! -f "$ROOT/backend/.env" ]; then
  export APP_ENV=development
fi

if port_open 8000; then
  echo "Backend port 8000 already in use"
else
  (
    cd "$ROOT/backend"
    nohup "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >"$ROOT/backend/dev.log" 2>"$ROOT/backend/dev-error.log" &
    echo "Backend PID $!"
  )
  for _ in $(seq 1 90); do
    if port_open 8000; then break; fi
    sleep 0.5
  done
  if ! port_open 8000; then
    echo "Backend failed to start. See backend/dev-error.log" >&2
    exit 1
  fi
fi

if port_open 5173; then
  echo "Frontend port 5173 already in use"
else
  (
    cd "$ROOT/frontend"
    nohup node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort >"$ROOT/frontend/dev.log" 2>"$ROOT/frontend/dev-error.log" &
    echo "Frontend PID $!"
  )
  for _ in $(seq 1 90); do
    if port_open 5173; then break; fi
    sleep 0.5
  done
  if ! port_open 5173; then
    echo "Frontend failed to start. See frontend/dev-error.log" >&2
    exit 1
  fi
fi

echo "Open http://127.0.0.1:5173"

#!/usr/bin/env bash
# QLineMC Living Core — Ubuntu Manuel Başlatıcı (systemd olmayan/container ortamlar için)
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DISPLAY=":99"
export HOST="${HOST:-0.0.0.0}"
export PORT="${PORT:-3221}"
export LIBGL_ALWAYS_SOFTWARE=1
export GALLIUM_DRIVER=llvmpipe
export PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
[ ! -x "$PYTHON_BIN" ] && export PYTHON_BIN="$(command -v python3)"

if [ -f "$ROOT_DIR/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT_DIR/.env"
  set +a
fi

if ! pgrep -f "Xvfb :99" >/dev/null 2>&1 && command -v Xvfb >/dev/null 2>&1; then
  Xvfb :99 -screen 0 540x960x24 -ac >/dev/null 2>&1 &
  sleep 0.8
fi

if ! pgrep -f "autopilot_daemon.js" >/dev/null 2>&1; then
  nohup node "$ROOT_DIR/vds-habitat/autopilot_daemon.js" >"$ROOT_DIR/autopilot.log" 2>&1 &
fi

echo "[QLineMC] Soft-Flow Studio Panel başlatılıyor: http://0.0.0.0:${PORT}"
exec node "$ROOT_DIR/dashboard/server.js"

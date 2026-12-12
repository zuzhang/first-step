#!/usr/bin/env bash
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

"$ROOT/backend/.venv/bin/python" -m first_step.main &
API_PID=$!
(cd "$ROOT/frontend" && exec npm run dev) &
WEB_PID=$!

trap 'kill $API_PID $WEB_PID 2>/dev/null; wait 2>/dev/null; exit 0' INT TERM EXIT
wait

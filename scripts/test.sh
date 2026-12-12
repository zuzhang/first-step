#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
rc=0

(cd "$ROOT/backend" && .venv/bin/python -m pytest -q) || rc=1
(cd "$ROOT/frontend" && npx vitest run) || rc=1

exit $rc

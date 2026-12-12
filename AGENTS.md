# First Step – rules for all tasks

- Secrets and tokens (AI keys, Gmail OAuth tokens, etc.) are stored ONLY in macOS Keychain. Never write them to config files, the database, logs, test fixtures, or chat output.
- Tests use fake data and a fake AI client only. Tests must never call real external services or touch `data/first_step.db`; use a temporary database path.
- Test data must be made up and must not contain any real names, places, providers, or personal details.
- Keep each task narrowly scoped. Do not refactor or change unrelated code.
- API-first: every feature is exposed through a documented `/api` endpoint before or alongside any UI.
- Servers bind to 127.0.0.1 only.
- Verify changes by adding or updating automated tests and running `scripts/test.sh` once at the end, instead of repeated manual checks.
- Do not commit or push unless explicitly asked.

## Stack
- Backend: Python FastAPI + stdlib sqlite3, package `first_step` in `backend/`, venv at `backend/.venv` (no other Python package manager).
- Frontend: React + Vite + TypeScript, Vitest + React Testing Library.
- Ports: API 8710 (`FIRST_STEP_API_PORT`), frontend 5183. DB path: `FIRST_STEP_DB_PATH`.

# First Step – rules for all tasks

- Secrets and tokens (AI keys, Gmail OAuth tokens, etc.) are stored ONLY in macOS Keychain. Never write them to config files, the database, logs, test fixtures, or chat output.
- Tests use fake data and a fake AI client only. Tests must never call real external services or touch `data/first_step.db`; use a temporary database path.
- Test data must be made up and must not contain any real names, places, providers, or personal details.
- This repository is public. Test fixtures, seed data, examples, docs, prompt templates, and screenshots must use made-up data only. Never include real names, addresses, phone numbers, emails, clinics, doctors, insurers, account numbers, car details, or dates tied to the owner's life.
- Never commit OAuth client files (e.g., `client_secret*.json`), tokens, API keys, or `.env` files.
- Tool-neutral: this file is the single source of project rules for any AI coding tool. Do not write tool-specific instructions here and do not duplicate these rules elsewhere.
- AI provider-neutral: application code must call AI only through the project's AI interface (to be added later). Never import a specific AI vendor SDK in API routes, models, or business logic.
- Keep each task narrowly scoped. Do not refactor or change unrelated code.
- API-first: every feature is exposed through a documented `/api` endpoint before or alongside any UI.
- Servers bind to 127.0.0.1 only.
- Verify changes by adding or updating automated tests and running `scripts/test.sh` once at the end, instead of repeated manual checks.
- Do not commit or push unless explicitly asked.

## Stack
- Backend: Python FastAPI + stdlib sqlite3, package `first_step` in `backend/`, venv at `backend/.venv` (no other Python package manager).
- Frontend: React + Vite + TypeScript, Vitest + React Testing Library.
- Ports: API 8710 (`FIRST_STEP_API_PORT`), frontend 5183. DB path: `FIRST_STEP_DB_PATH`.

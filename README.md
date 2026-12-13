# First Step

A personal, local-only Mac app that helps me actually start life tasks I procrastinate on (phone calls, appointments, first-time chores). API-first: a Python FastAPI + SQLite backend and a React + Vite + TypeScript frontend, so a mobile client can reuse the same API later.

## See First Step in action
The previews below use fictional data. The "Open interactive mockup" links are interactive HTML design mockups, not a hosted demo: clone or download this repository and open them locally in a browser. Keep the files together in `docs/design/mockups/` so their navigation works.

### Today's Plan
See the next actions planned around your available time.

![Today's Plan showing next steps grouped into time slots](docs/design/previews/todays-plan.png)

[Open interactive mockup](docs/design/mockups/01-todays-plan.html)

### Task Detail
See the next step, its estimated time, and the task's own chat.

![Task Detail showing the next step, a step list, and a chat panel for the task](docs/design/previews/task-detail.png)

[Open interactive mockup](docs/design/mockups/05-task-detail.html)

### Communication Prep Pack
See a simple English script for a phone call or in-person conversation.

![Communication Prep Pack showing an opening line, likely questions with replies, and a checklist](docs/design/previews/prep-pack.png)

[Open interactive mockup](docs/design/mockups/06-prep-pack.html)

[Browse all mockups](docs/design/mockups/)

## Prerequisites
- Python 3.11+ (e.g. `brew install python@3.12`)
- Node.js 18+ and npm

## Setup
```sh
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -e "backend[dev]"
npm --prefix frontend install
```

## Run
```sh
scripts/dev.sh
```
Ctrl+C stops both servers.

## Test
```sh
scripts/test.sh
```

## Real AI (optional)
The default provider is a fake one. To use GitHub Copilot (needs the Copilot CLI logged in; no token is stored):
```sh
FIRST_STEP_AI_PROVIDER=copilot scripts/dev.sh
```
Optional: `FIRST_STEP_AI_MODEL=<model id>`; unset uses the Copilot default.

## Defaults
- Backend API: http://127.0.0.1:8710 (`FIRST_STEP_API_PORT`); docs at `/api/docs`
- Frontend: http://127.0.0.1:5183
- SQLite: `data/first_step.db` (`FIRST_STEP_DB_PATH`)

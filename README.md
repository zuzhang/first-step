# First Step

A personal, local-only Mac app that helps me actually start life tasks I procrastinate on (phone calls, appointments, first-time chores). API-first: a Python FastAPI + SQLite backend and a React + Vite + TypeScript frontend, so a mobile client can reuse the same API later.

## Prerequisites
- Python 3.9+
- Node.js 18+ and npm

## Setup
```sh
python3 -m venv backend/.venv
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

## Defaults
- Backend API: http://127.0.0.1:8710 (`FIRST_STEP_API_PORT`); docs at `/api/docs`
- Frontend: http://127.0.0.1:5183
- SQLite: `data/first_step.db` (`FIRST_STEP_DB_PATH`)

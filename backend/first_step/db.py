import os
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def db_path() -> Path:
    raw = os.environ.get("FIRST_STEP_DB_PATH")
    return Path(raw) if raw else REPO_ROOT / "data" / "first_step.db"


def check_database() -> bool:
    try:
        conn = sqlite3.connect(db_path())
        try:
            conn.execute("SELECT 1").fetchone()
        finally:
            conn.close()
        return True
    except sqlite3.Error:
        return False

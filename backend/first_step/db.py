import os
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

MIGRATIONS = [
    """
    CREATE TABLE tasks (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'general',
        status TEXT NOT NULL DEFAULT 'not_started',
        estimated_minutes INTEGER NULL,
        due_on TEXT NULL,
        follow_up_on TEXT NULL,
        notes TEXT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        completed_at TEXT NULL
    );
    CREATE TABLE steps (
        id INTEGER PRIMARY KEY,
        task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        text TEXT NOT NULL,
        estimated_minutes INTEGER NULL,
        done_at TEXT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX idx_steps_task_position ON steps(task_id, position);
    """,
    """
    CREATE TABLE messages (
        id INTEGER PRIMARY KEY,
        task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX idx_messages_task ON messages(task_id, id);
    CREATE TABLE profile (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        about_me TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL
    );
    INSERT INTO profile (id, about_me, updated_at)
        VALUES (1, '', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
    """,
    """
    CREATE TABLE prep_packs (
        task_id INTEGER PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE time_slots (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        days TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        calls_ok INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE planning_settings (
        id INTEGER PRIMARY KEY CHECK(id = 1),
        utilization_percent INTEGER NOT NULL DEFAULT 70,
        updated_at TEXT NOT NULL
    );
    INSERT INTO planning_settings (id, utilization_percent, updated_at)
        VALUES (1, 70, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
    CREATE TABLE daily_plans (
        id INTEGER PRIMARY KEY,
        plan_date TEXT NOT NULL UNIQUE,
        utilization_percent INTEGER NOT NULL DEFAULT 70,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE daily_plan_items (
        id INTEGER PRIMARY KEY,
        plan_id INTEGER NOT NULL REFERENCES daily_plans(id) ON DELETE CASCADE,
        task_id INTEGER NULL REFERENCES tasks(id) ON DELETE SET NULL,
        step_id INTEGER NULL REFERENCES steps(id) ON DELETE SET NULL,
        slot_id INTEGER NULL REFERENCES time_slots(id) ON DELETE SET NULL,
        task_title TEXT NOT NULL,
        step_text TEXT NOT NULL,
        position INTEGER NOT NULL,
        estimated_minutes INTEGER NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('planned', 'completed', 'missed', 'not_today')),
        completed_at TEXT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_plan_items_plan ON daily_plan_items(plan_id, position);
    """,
    """
    ALTER TABLE steps ADD COLUMN communication_type TEXT NOT NULL DEFAULT 'none'
        CHECK (communication_type IN ('none', 'phone_call', 'in_person'))
    """,
    """
    ALTER TABLE steps ADD COLUMN communication_revision INTEGER NOT NULL DEFAULT 0;
    DROP TABLE prep_packs;
    CREATE TABLE step_prep_packs (
        step_id INTEGER PRIMARY KEY REFERENCES steps(id) ON DELETE CASCADE,
        communication_type TEXT NOT NULL CHECK (communication_type IN ('phone_call', 'in_person')),
        communication_revision INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
]


def db_path() -> Path:
    raw = os.environ.get("FIRST_STEP_DB_PATH")
    return Path(raw) if raw else REPO_ROOT / "data" / "first_step.db"


def connect() -> sqlite3.Connection:
    # check_same_thread=False: FastAPI may run a dependency and its endpoint on different worker threads.
    conn = sqlite3.connect(db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, sql in enumerate(MIGRATIONS, start=1):
        if number > version:
            conn.executescript(f"BEGIN;{sql};PRAGMA user_version = {number};COMMIT;")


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

import sqlite3
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from .db import connect
from .schemas import StepCreate, StepPatch, TaskCreate, TaskOut, TaskPatch, TaskStatus

router = APIRouter(prefix="/tasks", tags=["tasks"])

STATUS_ORDER = (
    "CASE status WHEN 'ready' THEN 0 WHEN 'in_progress' THEN 1 "
    "WHEN 'not_started' THEN 2 WHEN 'waiting' THEN 3 ELSE 4 END"
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _task_row(conn: sqlite3.Connection, task_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Task not found")
    return row


def _step_row(conn: sqlite3.Connection, task_id: int, step_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM steps WHERE id = ? AND task_id = ?", (step_id, task_id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Step not found")
    return row


def _step_out(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "position": row["position"],
        "text": row["text"],
        "estimated_minutes": row["estimated_minutes"],
        "done": row["done_at"] is not None,
        "done_at": row["done_at"],
        "communication_type": row["communication_type"],
    }


def _task_out(rows: List[sqlite3.Row], conn: sqlite3.Connection) -> List[dict]:
    steps: Dict[int, List[dict]] = {row["id"]: [] for row in rows}
    if rows:
        marks = ",".join("?" * len(rows))
        for s in conn.execute(
            f"SELECT * FROM steps WHERE task_id IN ({marks}) ORDER BY task_id, position",
            [row["id"] for row in rows],
        ):
            steps[s["task_id"]].append(_step_out(s))
    out = []
    for row in rows:
        task_steps = steps[row["id"]]
        item = {k: row[k] for k in row.keys()}
        item["steps"] = task_steps
        item["next_step"] = next((s for s in task_steps if not s["done"]), None)
        out.append(item)
    return out


def _one(conn: sqlite3.Connection, task_id: int) -> dict:
    return _task_out([_task_row(conn, task_id)], conn)[0]


def _touch(conn: sqlite3.Connection, task_id: int, **extra) -> None:
    fields = {"updated_at": now(), **extra}
    sets = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE tasks SET {sets} WHERE id = ?", [*fields.values(), task_id])


@router.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, conn: sqlite3.Connection = Depends(get_conn)):
    ts = now()
    cur = conn.execute(
        "INSERT INTO tasks (title, kind, estimated_minutes, due_on, notes, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (body.title, body.kind, body.estimated_minutes, body.due_on, body.notes, ts, ts),
    )
    return _one(conn, cur.lastrowid)


@router.get("", response_model=List[TaskOut])
def list_tasks(
    status: Optional[List[TaskStatus]] = Query(None),
    conn: sqlite3.Connection = Depends(get_conn),
):
    if status:
        statuses = sorted(set(status))
    else:
        statuses = ["not_started", "ready", "in_progress", "waiting"]
    marks = ",".join("?" * len(statuses))
    rows = conn.execute(
        f"SELECT * FROM tasks WHERE status IN ({marks}) ORDER BY {STATUS_ORDER}, created_at, id",
        statuses,
    ).fetchall()
    return _task_out(rows, conn)


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    return _one(conn, task_id)


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskPatch, conn: sqlite3.Connection = Depends(get_conn)):
    row = _task_row(conn, task_id)
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        return _one(conn, task_id)

    new_status = updates.get("status", row["status"])
    if updates.get("follow_up_on") is not None and new_status != "waiting":
        raise HTTPException(422, "follow_up_on is allowed only when status is waiting")

    if "status" in updates:
        if new_status != "waiting":
            updates["follow_up_on"] = None
        if new_status != "done":
            updates["completed_at"] = None
        elif row["status"] != "done":
            updates["completed_at"] = now()

    _touch(conn, task_id, **updates)
    return _one(conn, task_id)


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _task_row(conn, task_id)
    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return Response(status_code=204)


@router.post("/{task_id}/steps", response_model=TaskOut, status_code=201)
def add_step(task_id: int, body: StepCreate, conn: sqlite3.Connection = Depends(get_conn)):
    task = _task_row(conn, task_id)
    count = conn.execute("SELECT COUNT(*) FROM steps WHERE task_id = ?", (task_id,)).fetchone()[0]
    position = count if body.position is None else body.position
    if position > count:
        raise HTTPException(422, f"position must be between 0 and {count}")
    conn.execute(
        "UPDATE steps SET position = position + 1 WHERE task_id = ? AND position >= ?",
        (task_id, position),
    )
    conn.execute(
        "INSERT INTO steps (task_id, position, text, estimated_minutes, communication_type, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (task_id, position, body.text, body.estimated_minutes, body.communication_type, now()),
    )
    extra = {"status": "ready"} if task["status"] == "not_started" else {}
    _touch(conn, task_id, **extra)
    return _one(conn, task_id)


@router.patch("/{task_id}/steps/{step_id}", response_model=TaskOut)
def update_step(
    task_id: int, step_id: int, body: StepPatch, conn: sqlite3.Connection = Depends(get_conn)
):
    updates = body.model_dump(exclude_unset=True)
    if "communication_type" in updates:
        # Take the write lock first so the compare, revision bump and pack delete are atomic.
        conn.execute("BEGIN IMMEDIATE")
    _task_row(conn, task_id)
    step = _step_row(conn, task_id, step_id)
    if updates:
        if updates.get("communication_type", step["communication_type"]) != step["communication_type"]:
            conn.execute(
                "UPDATE steps SET communication_revision = communication_revision + 1 WHERE id = ?",
                (step_id,),
            )
            conn.execute("DELETE FROM step_prep_packs WHERE step_id = ?", (step_id,))
        sets = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE steps SET {sets} WHERE id = ?", [*updates.values(), step_id])
        _touch(conn, task_id)
    return _one(conn, task_id)


@router.post("/{task_id}/steps/{step_id}/complete", response_model=TaskOut)
def complete_step(task_id: int, step_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    task = _task_row(conn, task_id)
    step = _step_row(conn, task_id, step_id)
    if step["done_at"] is None:
        conn.execute("UPDATE steps SET done_at = ? WHERE id = ?", (now(), step_id))
        extra = {"status": "in_progress"} if task["status"] == "ready" else {}
        _touch(conn, task_id, **extra)
    return _one(conn, task_id)


@router.delete("/{task_id}/steps/{step_id}", status_code=204)
def delete_step(task_id: int, step_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _task_row(conn, task_id)
    step = _step_row(conn, task_id, step_id)
    conn.execute("DELETE FROM steps WHERE id = ?", (step_id,))
    conn.execute(
        "UPDATE steps SET position = position - 1 WHERE task_id = ? AND position > ?",
        (task_id, step["position"]),
    )
    _touch(conn, task_id)
    return Response(status_code=204)

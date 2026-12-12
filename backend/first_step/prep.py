import json
import logging
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from .ai import AIClient, AIError, get_ai_client, validate_prep_pack
from .chat import _context, _insert_message
from .schemas import PrepPackIn, PrepPackOut
from .tasks import _task_row, get_conn, now

logger = logging.getLogger("first_step")

router = APIRouter(tags=["prep"])


def _out(row: sqlite3.Row) -> dict:
    return {**json.loads(row["content"]), "created_at": row["created_at"], "updated_at": row["updated_at"]}


def _saved(conn: sqlite3.Connection, task_id: int):
    return conn.execute("SELECT * FROM prep_packs WHERE task_id = ?", (task_id,)).fetchone()


@router.get("/tasks/{task_id}/prep-pack", response_model=PrepPackOut)
def get_prep_pack(task_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _task_row(conn, task_id)
    row = _saved(conn, task_id)
    if row is None:
        raise HTTPException(404, "No prep pack")
    return _out(row)


@router.post("/tasks/{task_id}/prep-pack", response_model=PrepPackOut)
def make_prep_pack(
    task_id: int,
    body: Optional[PrepPackIn] = None,
    conn: sqlite3.Connection = Depends(get_conn),
    ai: AIClient = Depends(get_ai_client),
):
    task = _task_row(conn, task_id)
    if task["kind"] != "call":
        raise HTTPException(409, "Prep packs are for call tasks")
    feedback = body.feedback if body and body.feedback else None
    if feedback:
        _insert_message(conn, task_id, "user", f"Prep pack feedback: {feedback}")
        conn.commit()  # keep the feedback even if generation fails
    try:
        pack = validate_prep_pack(ai.prep_pack(_context(conn, task_id)))
    except Exception as e:  # any provider or validation failure; log only codes
        if not str(e).startswith("Prep"):  # validation already logged its reason
            logger.warning(
                "AI prep pack failed: %s%s", type(e).__name__, f" ({e})" if isinstance(e, AIError) else ""
            )
        raise HTTPException(502, "AI prep pack failed")
    ts = now()
    conn.execute(
        "INSERT INTO prep_packs (task_id, content, created_at, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(task_id) DO UPDATE SET content = excluded.content, updated_at = excluded.updated_at",
        (task_id, json.dumps(pack.model_dump()), ts, ts),
    )
    return _out(_saved(conn, task_id))

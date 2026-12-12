import json
import logging
import re
import sqlite3
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from .ai import AIClient, AIError, ChatContext, ChatMessage, PrepTarget, get_ai_client, validate_prep_pack
from .chat import _context, _insert_message
from .schemas import PrepPackIn, PrepPackOut
from .tasks import _step_row, _task_row, get_conn, now

logger = logging.getLogger("first_step")

router = APIRouter(tags=["prep"])

FEEDBACK_PREFIX = "Prep pack feedback"
_TAGGED = re.compile(rf"^{FEEDBACK_PREFIX} \[step (\d+), revision (\d+)\]: ")


def _out(row: sqlite3.Row) -> dict:
    return {
        **json.loads(row["content"]),
        "communication_type": row["communication_type"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _saved(conn: sqlite3.Connection, step_id: int):
    return conn.execute("SELECT * FROM step_prep_packs WHERE step_id = ?", (step_id,)).fetchone()


def _eligible(conn: sqlite3.Connection, step: sqlite3.Row) -> bool:
    """True when the step is its task's current (first unfinished) step and involves communication."""
    if step["communication_type"] == "none" or step["done_at"] is not None:
        return False
    first = conn.execute(
        "SELECT id FROM steps WHERE task_id = ? AND done_at IS NULL ORDER BY position LIMIT 1",
        (step["task_id"],),
    ).fetchone()
    return first is not None and first["id"] == step["id"]


def _target_step(conn: sqlite3.Connection, task_id: int, step_id: int) -> sqlite3.Row:
    _task_row(conn, task_id)
    step = _step_row(conn, task_id, step_id)
    if not _eligible(conn, step):
        raise HTTPException(409, "Step is not the current communication step")
    return step


def _scoped_context(conn: sqlite3.Connection, task_id: int, step_id: int, revision: int) -> ChatContext:
    """Task context where prep feedback is limited to this step and communication revision."""
    ctx = _context(conn, task_id)
    history = []
    for m in ctx.history:
        if m.role == "user" and m.content.startswith(FEEDBACK_PREFIX):
            tagged = _TAGGED.match(m.content)
            if not tagged or (int(tagged[1]), int(tagged[2])) != (step_id, revision):
                continue
            m = ChatMessage(role=m.role, content=f"{FEEDBACK_PREFIX}: {m.content[tagged.end():]}")
        history.append(m)
    return ChatContext(about_me=ctx.about_me, task=ctx.task, history=history)


@router.get("/tasks/{task_id}/steps/{step_id}/prep-pack", response_model=PrepPackOut)
def get_prep_pack(task_id: int, step_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _target_step(conn, task_id, step_id)
    row = _saved(conn, step_id)
    if row is None:
        raise HTTPException(404, "No prep pack")
    return _out(row)


@router.post("/tasks/{task_id}/steps/{step_id}/prep-pack", response_model=PrepPackOut)
def make_prep_pack(
    task_id: int,
    step_id: int,
    body: Optional[PrepPackIn] = None,
    conn: sqlite3.Connection = Depends(get_conn),
    ai: AIClient = Depends(get_ai_client),
):
    step = _target_step(conn, task_id, step_id)
    existing = _saved(conn, step_id)
    if existing is not None and not (body and body.regenerate):
        return _out(existing)
    ctype, revision = step["communication_type"], step["communication_revision"]
    feedback = body.feedback if body and body.feedback else None
    if feedback:
        _insert_message(
            conn, task_id, "user", f"{FEEDBACK_PREFIX} [step {step_id}, revision {revision}]: {feedback}"
        )
        conn.commit()  # keep the feedback even if generation fails
    try:
        raw = ai.prep_pack(
            _scoped_context(conn, task_id, step_id, revision), PrepTarget(step["text"], ctype)
        )
        pack = validate_prep_pack(raw)
    except Exception as e:  # any provider or validation failure; log only codes
        if not str(e).startswith("Prep"):  # validation already logged its reason
            logger.warning(
                "AI prep pack failed: %s%s", type(e).__name__, f" ({e})" if isinstance(e, AIError) else ""
            )
        raise HTTPException(502, "AI prep pack failed")
    if ctype == "in_person":
        pack.no_call_option = None

    # No write lock was held during the AI call; take it now and recheck before saving.
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    fresh = conn.execute(
        "SELECT * FROM steps WHERE id = ? AND task_id = ?", (step_id, task_id)
    ).fetchone()
    if (
        fresh is None
        or not _eligible(conn, fresh)
        or fresh["communication_type"] != ctype
        or fresh["communication_revision"] != revision
    ):
        raise HTTPException(409, "Step changed while the prep pack was being prepared")
    ts = now()
    conn.execute(
        "INSERT INTO step_prep_packs "
        "(step_id, communication_type, communication_revision, content, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(step_id) DO UPDATE SET communication_type = excluded.communication_type, "
        "communication_revision = excluded.communication_revision, "
        "content = excluded.content, updated_at = excluded.updated_at",
        (step_id, ctype, revision, json.dumps(pack.model_dump()), ts, ts),
    )
    return _out(_saved(conn, step_id))

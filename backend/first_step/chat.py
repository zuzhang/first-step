import logging
import sqlite3
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from typing_extensions import Annotated

from .ai import (
    AIClient,
    AIError,
    ChatContext,
    ChatMessage,
    StepInfo,
    TaskSnapshot,
    get_ai_client,
    validate_suggestions,
)
from .schemas import TaskOut
from .tasks import _one, _task_row, _touch, get_conn, now

logger = logging.getLogger("first_step")

HISTORY_LIMIT = 40

router = APIRouter(tags=["chat"])


class MessageIn(BaseModel):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class MessageOut(BaseModel):
    id: int
    task_id: int
    role: str
    content: str
    created_at: str


class MessagePair(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut


class ProfileIn(BaseModel):
    about_me: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]


class ProfileOut(BaseModel):
    about_me: str
    updated_at: str


def _profile(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT about_me, updated_at FROM profile WHERE id = 1").fetchone()
    return {"about_me": row["about_me"], "updated_at": row["updated_at"]}


def _insert_message(conn: sqlite3.Connection, task_id: int, role: str, content: str) -> dict:
    ts = now()
    cur = conn.execute(
        "INSERT INTO messages (task_id, role, content, created_at) VALUES (?, ?, ?, ?)",
        (task_id, role, content, ts),
    )
    return {"id": cur.lastrowid, "task_id": task_id, "role": role, "content": content, "created_at": ts}


def _context(conn: sqlite3.Connection, task_id: int) -> ChatContext:
    task = _one(conn, task_id)
    rows = conn.execute(
        "SELECT role, content FROM messages WHERE task_id = ? ORDER BY id DESC LIMIT ?",
        (task_id, HISTORY_LIMIT),
    ).fetchall()
    snapshot = TaskSnapshot(
        title=task["title"],
        kind=task["kind"],
        status=task["status"],
        estimated_minutes=task["estimated_minutes"],
        due_on=task["due_on"],
        follow_up_on=task["follow_up_on"],
        notes=task["notes"],
        steps=[StepInfo(text=s["text"], done=s["done"]) for s in task["steps"]],
        next_step=task["next_step"]["text"] if task["next_step"] else None,
    )
    history = [ChatMessage(role=r["role"], content=r["content"]) for r in reversed(rows)]
    return ChatContext(about_me=_profile(conn)["about_me"], task=snapshot, history=history)


@router.get("/profile", response_model=ProfileOut)
def get_profile(conn: sqlite3.Connection = Depends(get_conn)):
    return _profile(conn)


@router.put("/profile", response_model=ProfileOut)
def put_profile(body: ProfileIn, conn: sqlite3.Connection = Depends(get_conn)):
    conn.execute(
        "UPDATE profile SET about_me = ?, updated_at = ? WHERE id = 1", (body.about_me, now())
    )
    return _profile(conn)


@router.get("/tasks/{task_id}/messages", response_model=List[MessageOut])
def list_messages(task_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _task_row(conn, task_id)
    rows = conn.execute("SELECT * FROM messages WHERE task_id = ? ORDER BY id", (task_id,))
    return [dict(r) for r in rows]


@router.post("/tasks/{task_id}/messages", response_model=MessagePair, status_code=201)
def post_message(
    task_id: int,
    body: MessageIn,
    conn: sqlite3.Connection = Depends(get_conn),
    ai: AIClient = Depends(get_ai_client),
):
    _task_row(conn, task_id)
    user_message = _insert_message(conn, task_id, "user", body.content)
    # Commit now so the user's message survives an AI failure.
    conn.commit()

    reply: Optional[str] = None
    try:
        reply = ai.reply(_context(conn, task_id))
    except Exception as e:  # any provider failure; log only the error type
        logger.warning("AI reply failed: %s", type(e).__name__)
    if not isinstance(reply, str) or not reply.strip():
        raise HTTPException(502, "AI reply failed")

    assistant_message = _insert_message(conn, task_id, "assistant", reply)
    return {"user_message": user_message, "assistant_message": assistant_message}


def _minutes(s) -> str:
    return f" (~{s.estimated_minutes} min)" if s.estimated_minutes else ""


def _suggest(conn: sqlite3.Connection, ai: AIClient, task_id: int, mode: str, next_step):
    try:
        return validate_suggestions(mode, ai.suggest_steps(_context(conn, task_id), mode), next_step)
    except Exception as e:  # any provider or validation failure; log only the error type
        if not str(e).startswith("InvalidSuggestions:"):  # those are logged in detail by validation
            logger.warning(
                "AI suggestion failed: %s%s",
                type(e).__name__,
                f" ({e})" if isinstance(e, AIError) else "",
            )
        raise HTTPException(502, "AI suggestion failed")


def _insert_step(conn: sqlite3.Connection, task_id: int, position: int, text: str, minutes, communication_type: str) -> None:
    conn.execute(
        "UPDATE steps SET position = position + 1 WHERE task_id = ? AND position >= ?",
        (task_id, position),
    )
    conn.execute(
        "INSERT INTO steps (task_id, position, text, estimated_minutes, communication_type, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (task_id, position, text, minutes, communication_type, now()),
    )


@router.post("/tasks/{task_id}/ai/first-step", response_model=TaskOut)
def ai_first_step(
    task_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    ai: AIClient = Depends(get_ai_client),
):
    task = _one(conn, task_id)
    if task["next_step"] is not None:
        raise HTTPException(409, "Task already has a next step")
    suggestions = _suggest(conn, ai, task_id, "first", None)
    position = len(task["steps"])
    for i, s in enumerate(suggestions):
        _insert_step(conn, task_id, position + i, s.text, s.estimated_minutes, s.communication_type)
    _touch(conn, task_id, **({"status": "ready"} if task["status"] == "not_started" else {}))
    lines = "\n".join(f"{i}. {s.text}{_minutes(s)}" for i, s in enumerate(suggestions, 1))
    _insert_message(conn, task_id, "assistant", f"Added steps:\n{lines}")
    return _one(conn, task_id)


@router.post("/tasks/{task_id}/ai/smaller", response_model=TaskOut)
def ai_smaller(
    task_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    ai: AIClient = Depends(get_ai_client),
):
    task = _one(conn, task_id)
    current = task["next_step"]
    if current is None:
        raise HTTPException(409, "No current step")
    (s,) = _suggest(conn, ai, task_id, "smaller", current["text"])
    _insert_step(conn, task_id, current["position"], s.text, s.estimated_minutes, s.communication_type)
    _touch(conn, task_id)
    _insert_message(conn, task_id, "assistant", f"Made it smaller: {s.text}{_minutes(s)}")
    return _one(conn, task_id)

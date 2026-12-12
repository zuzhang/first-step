import logging
import sqlite3
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from typing_extensions import Annotated

from .ai import AIClient, ChatContext, ChatMessage, StepInfo, TaskSnapshot, get_ai_client
from .tasks import _one, _task_row, get_conn, now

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

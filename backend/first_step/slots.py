import re
import sqlite3
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints, field_validator
from typing_extensions import Annotated

from .tasks import get_conn, now

router = APIRouter(tags=["time-slots"])

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _minutes(value: str) -> int:
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def _check_time(value: str) -> str:
    if not _HHMM.match(value):
        raise ValueError("Time must be HH:MM (24h)")
    return value


def _check_days(days: List[int]) -> List[int]:
    if not 1 <= len(days) <= 7 or any(not 1 <= d <= 7 for d in days) or len(set(days)) != len(days):
        raise ValueError("Days must be 1-7 unique weekdays (1=Mon..7=Sun)")
    return sorted(days)


class SlotIn(BaseModel):
    name: Name
    days: List[int]
    start_time: str
    end_time: str
    calls_ok: bool

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        return _check_days(v)

    @field_validator("start_time", "end_time")
    @classmethod
    def _time(cls, v):
        return _check_time(v)


class SlotPatch(BaseModel):
    name: Optional[Name] = None
    days: Optional[List[int]] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    calls_ok: Optional[bool] = None

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        return _check_days(v) if v is not None else v

    @field_validator("start_time", "end_time")
    @classmethod
    def _time(cls, v):
        return _check_time(v) if v is not None else v


class SlotOut(BaseModel):
    id: int
    name: str
    days: List[int]
    start_time: str
    end_time: str
    calls_ok: bool
    minutes: int


def _out(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "days": [int(d) for d in row["days"].split(",")],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "calls_ok": bool(row["calls_ok"]),
        "minutes": _minutes(row["end_time"]) - _minutes(row["start_time"]),
    }


def _validate_slot(conn: sqlite3.Connection, slot: dict, own_id: Optional[int]) -> None:
    length = _minutes(slot["end_time"]) - _minutes(slot["start_time"])
    if length <= 0:
        raise HTTPException(422, "End time must be after start time")
    if not 5 <= length <= 720:
        raise HTTPException(422, "A slot must be 5 to 720 minutes long")
    start, end, days = _minutes(slot["start_time"]), _minutes(slot["end_time"]), set(slot["days"])
    for other in conn.execute("SELECT * FROM time_slots WHERE id IS NOT ?", (own_id,)):
        o = _out(other)
        if days & set(o["days"]) and start < _minutes(o["end_time"]) and _minutes(o["start_time"]) < end:
            raise HTTPException(409, f"Overlaps {o['name']}")


def _get(conn: sqlite3.Connection, slot_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM time_slots WHERE id = ?", (slot_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Time slot not found")
    return row


def _insert(conn: sqlite3.Connection, slot: dict) -> int:
    ts = now()
    cur = conn.execute(
        "INSERT INTO time_slots (name, days, start_time, end_time, calls_ok, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            slot["name"],
            ",".join(str(d) for d in sorted(slot["days"])),
            slot["start_time"],
            slot["end_time"],
            int(slot["calls_ok"]),
            ts,
            ts,
        ),
    )
    return cur.lastrowid


def _all(conn: sqlite3.Connection) -> List[dict]:
    slots = [_out(r) for r in conn.execute("SELECT * FROM time_slots")]
    return sorted(slots, key=lambda s: (s["days"][0], s["start_time"], s["id"]))


@router.get("/time-slots", response_model=List[SlotOut])
def list_slots(conn: sqlite3.Connection = Depends(get_conn)):
    return _all(conn)


@router.post("/time-slots", response_model=SlotOut, status_code=201)
def create_slot(body: SlotIn, conn: sqlite3.Connection = Depends(get_conn)):
    slot = body.model_dump()
    _validate_slot(conn, slot, None)
    return _out(_get(conn, _insert(conn, slot)))


@router.post("/time-slots/examples", response_model=List[SlotOut], status_code=201)
def add_examples(conn: sqlite3.Connection = Depends(get_conn)):
    if conn.execute("SELECT 1 FROM time_slots LIMIT 1").fetchone():
        raise HTTPException(409, "Slots already exist")
    for name, days, start, end, calls in [
        ("Lunch", [1, 2, 3, 4, 5], "12:30", "13:00", True),
        ("Evening", [1, 2, 3, 4, 5], "19:30", "21:00", False),
        ("Saturday morning", [6], "09:00", "11:00", True),
    ]:
        _insert(conn, dict(name=name, days=days, start_time=start, end_time=end, calls_ok=calls))
    return _all(conn)


@router.patch("/time-slots/{slot_id}", response_model=SlotOut)
def update_slot(slot_id: int, body: SlotPatch, conn: sqlite3.Connection = Depends(get_conn)):
    current = _out(_get(conn, slot_id))
    merged = {**current, **body.model_dump(exclude_unset=True, exclude_none=True)}
    _validate_slot(conn, merged, slot_id)
    conn.execute(
        "UPDATE time_slots SET name = ?, days = ?, start_time = ?, end_time = ?, calls_ok = ?, updated_at = ? "
        "WHERE id = ?",
        (
            merged["name"],
            ",".join(str(d) for d in merged["days"]),
            merged["start_time"],
            merged["end_time"],
            int(merged["calls_ok"]),
            now(),
            slot_id,
        ),
    )
    return _out(_get(conn, slot_id))


@router.delete("/time-slots/{slot_id}", status_code=204)
def delete_slot(slot_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    _get(conn, slot_id)
    conn.execute("DELETE FROM time_slots WHERE id = ?", (slot_id,))
    return Response(status_code=204)

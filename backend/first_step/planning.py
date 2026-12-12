"""Deterministic daily planner. No AI, no HTTP: callers pass a connection and a local datetime."""

import sqlite3
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from .tasks import now as utc_now

DEFAULT_MINUTES = 10
DUE_SOON_DAYS = 3


class PlanError(Exception):
    """Invalid planning operation; the API maps it to HTTP 409."""


def local_now() -> datetime:
    """Current time in the Mac's local timezone. Tests patch this to freeze the clock."""
    return datetime.now().astimezone()


def _minutes(value: str) -> int:
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def capacity(slot_minutes: int, utilization: int) -> int:
    return slot_minutes * utilization // 100


def get_utilization(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT utilization_percent FROM planning_settings WHERE id = 1").fetchone()[0]


def set_utilization(conn: sqlite3.Connection, value: int) -> None:
    conn.execute(
        "UPDATE planning_settings SET utilization_percent = ?, updated_at = ? WHERE id = 1",
        (value, utc_now()),
    )


def day_slots(conn: sqlite3.Connection, plan_date: date) -> List[dict]:
    """Slots configured for the weekday, ordered by start_time then id."""
    out = []
    for row in conn.execute("SELECT * FROM time_slots"):
        if plan_date.isoweekday() in [int(d) for d in row["days"].split(",")]:
            out.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "start": _minutes(row["start_time"]),
                    "end": _minutes(row["end_time"]),
                    "start_time": row["start_time"],
                    "end_time": row["end_time"],
                    "calls_ok": bool(row["calls_ok"]),
                }
            )
    return sorted(out, key=lambda s: (s["start_time"], s["id"]))


def slot_allows(communication_type: Optional[str], slot: dict) -> bool:
    """The one slot-eligibility rule: only phone calls need a Calls OK slot."""
    return communication_type != "phone_call" or slot["calls_ok"]


def _clock_minutes(now: datetime) -> int:
    return now.hour * 60 + now.minute


def slot_expired(slot: dict, plan_date: date, now: datetime) -> bool:
    today = now.date()
    return plan_date < today or (plan_date == today and slot["end"] <= _clock_minutes(now))


def available(slot: dict, plan_date: date, now: datetime, utilization: int, used: int) -> int:
    """Minutes still plannable in a slot, given minutes already committed to it."""
    full = capacity(slot["end"] - slot["start"], utilization)
    if slot_expired(slot, plan_date, now):
        return 0
    base = full
    if plan_date == now.date() and slot["start"] < _clock_minutes(now):
        base = min(full, capacity(slot["end"] - _clock_minutes(now), utilization))
    return max(0, min(base, full - used))


def _candidates(conn: sqlite3.Connection, today: str, skip_tasks: set) -> tuple:
    """Eligible (task, next step) pairs in priority order, plus the count of tasks lacking a next step."""
    horizon = (date.fromisoformat(today) + timedelta(days=DUE_SOON_DAYS)).isoformat()
    eligible, without_step = [], 0
    for task in conn.execute("SELECT * FROM tasks WHERE status != 'done'"):
        if task["status"] == "waiting" and not (task["follow_up_on"] and task["follow_up_on"] <= today):
            continue
        step = conn.execute(
            "SELECT * FROM steps WHERE task_id = ? AND done_at IS NULL ORDER BY position LIMIT 1",
            (task["id"],),
        ).fetchone()
        if step is None:
            without_step += 1
            continue
        if task["id"] in skip_tasks:
            continue
        if task["due_on"] and task["due_on"] <= horizon:
            priority = 1
        else:
            priority = {"in_progress": 2, "ready": 3}.get(task["status"], 4)
        key = (priority, task["due_on"] or "9999-99-99", task["created_at"], task["id"])
        eligible.append((key, task, step))
    eligible.sort(key=lambda e: e[0])
    return [(t, s) for _, t, s in eligible], without_step


def count_without_next_step(conn: sqlite3.Connection, today: str) -> int:
    return _candidates(conn, today, set())[1]


def _estimate(task: sqlite3.Row, step: sqlite3.Row) -> int:
    return step["estimated_minutes"] or task["estimated_minutes"] or DEFAULT_MINUTES


def _fill(conn: sqlite3.Connection, plan_id: int, plan_date: date, now: datetime, utilization: int) -> None:
    """Place unfinished work around the completed items already stored for the plan."""
    completed = conn.execute(
        "SELECT task_id, slot_id, estimated_minutes FROM daily_plan_items "
        "WHERE plan_id = ? AND status = 'completed'",
        (plan_id,),
    ).fetchall()
    used: Dict[int, int] = {}
    for item in completed:
        if item["slot_id"] is not None:
            used[item["slot_id"]] = used.get(item["slot_id"], 0) + item["estimated_minutes"]
    slots = day_slots(conn, plan_date)
    room = {s["id"]: available(s, plan_date, now, utilization, used.get(s["id"], 0)) for s in slots}
    tasks, _ = _candidates(conn, plan_date.isoformat(), {i["task_id"] for i in completed})
    position = 0
    ts = utc_now()
    for task, step in tasks:
        minutes = _estimate(task, step)
        chosen: Optional[int] = None
        for slot in slots:
            if not slot_allows(step["communication_type"], slot):
                continue
            if room[slot["id"]] >= minutes:
                chosen = slot["id"]
                room[chosen] -= minutes
                break
        position += 1
        conn.execute(
            "INSERT INTO daily_plan_items (plan_id, task_id, step_id, slot_id, task_title, step_text, "
            "position, estimated_minutes, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                plan_id, task["id"], step["id"], chosen, task["title"], step["text"], position,
                minutes, "planned" if chosen else "not_today", ts, ts,
            ),
        )


def get_or_create_today(conn: sqlite3.Connection, now: datetime) -> sqlite3.Row:
    plan_date = now.date()
    ts = utc_now()
    utilization = get_utilization(conn)
    # The UNIQUE plan_date plus this write lock make concurrent first requests create exactly one plan.
    cur = conn.execute(
        "INSERT OR IGNORE INTO daily_plans (plan_date, utilization_percent, created_at, updated_at) "
        "VALUES (?, ?, ?, ?)",
        (plan_date.isoformat(), utilization, ts, ts),
    )
    plan = find_plan(conn, plan_date.isoformat())
    if cur.rowcount == 1:
        _fill(conn, plan["id"], plan_date, now, utilization)
    return plan


def find_plan(conn: sqlite3.Connection, plan_date: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM daily_plans WHERE plan_date = ?", (plan_date,)).fetchone()


def replan(conn: sqlite3.Connection, now: datetime) -> sqlite3.Row:
    plan = find_plan(conn, now.date().isoformat())
    if plan is None:
        return get_or_create_today(conn, now)
    utilization = get_utilization(conn)
    conn.execute("DELETE FROM daily_plan_items WHERE plan_id = ? AND status != 'completed'", (plan["id"],))
    conn.execute(
        "UPDATE daily_plans SET utilization_percent = ?, updated_at = ? WHERE id = ?",
        (utilization, utc_now(), plan["id"]),
    )
    _fill(conn, plan["id"], now.date(), now, utilization)
    return find_plan(conn, plan["plan_date"])


def sync_external_completions(conn: sqlite3.Connection, plan_id: int) -> None:
    """Items whose step was finished elsewhere (e.g. on the task page) become completed."""
    rows = conn.execute(
        "SELECT i.id, s.done_at FROM daily_plan_items i JOIN steps s ON s.id = i.step_id "
        "WHERE i.plan_id = ? AND i.status != 'completed' AND s.done_at IS NOT NULL",
        (plan_id,),
    ).fetchall()
    for row in rows:
        conn.execute(
            "UPDATE daily_plan_items SET status = 'completed', completed_at = ?, updated_at = ? WHERE id = ?",
            (row["done_at"], utc_now(), row["id"]),
        )


def get_item(conn: sqlite3.Connection, item_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT i.*, p.plan_date, p.utilization_percent FROM daily_plan_items i "
        "JOIN daily_plans p ON p.id = i.plan_id WHERE i.id = ?",
        (item_id,),
    ).fetchone()


def move_item(conn: sqlite3.Connection, item: sqlite3.Row, now: datetime) -> None:
    """Move to the next suitable slot later today, or to Not Today. Other items are untouched."""
    plan_date = date.fromisoformat(item["plan_date"])
    if item["status"] == "completed":
        raise PlanError("Completed items can't be moved")
    if plan_date != now.date():
        raise PlanError("Only today's plan can be changed")
    utilization = item["utilization_percent"]
    slots = day_slots(conn, plan_date)
    current = next((s for s in slots if s["id"] == item["slot_id"]), None)
    # The exact referenced step decides, not the task's current step; a missing step has no type.
    step = None
    if item["step_id"] is not None:
        step = conn.execute(
            "SELECT communication_type FROM steps WHERE id = ?", (item["step_id"],)
        ).fetchone()
    communication_type = step["communication_type"] if step else None
    used: Dict[int, int] = {}
    for row in conn.execute(
        "SELECT slot_id, estimated_minutes FROM daily_plan_items "
        "WHERE plan_id = ? AND slot_id IS NOT NULL AND id != ?",
        (item["plan_id"], item["id"]),
    ):
        used[row["slot_id"]] = used.get(row["slot_id"], 0) + row["estimated_minutes"]
    chosen = None
    for slot in slots:
        if slot["id"] == item["slot_id"] or not slot_allows(communication_type, slot):
            continue
        if current and not slot_expired(current, plan_date, now) and slot["start"] <= current["start"]:
            continue
        if available(slot, plan_date, now, utilization, used.get(slot["id"], 0)) >= item["estimated_minutes"]:
            chosen = slot["id"]
            break
    position = conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM daily_plan_items "
        "WHERE plan_id = ? AND slot_id IS ?",
        (item["plan_id"], chosen),
    ).fetchone()[0]
    conn.execute(
        "UPDATE daily_plan_items SET slot_id = ?, position = ?, status = ?, updated_at = ? WHERE id = ?",
        (chosen, position, "planned" if chosen else "not_today", utc_now(), item["id"]),
    )

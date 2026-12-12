import sqlite3
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field
from typing_extensions import Annotated, Literal

from . import planning
from .tasks import complete_step, get_conn, now

router = APIRouter(tags=["planning"])

ItemStatus = Literal["planned", "completed", "missed", "not_today"]


class PlanningSettings(BaseModel):
    utilization_percent: Annotated[int, Field(strict=True, ge=10, le=100)]


class PlanItemOut(BaseModel):
    id: int
    task_id: Optional[int]
    task_title: str
    step_id: Optional[int]
    step_text: str
    estimated_minutes: int
    status: ItemStatus
    slot_id: Optional[int]
    position: int
    due_on: Optional[str]
    needs_call_friendly_slot: bool


class PlanSlotOut(BaseModel):
    slot_id: int
    name: str
    start_time: str
    end_time: str
    capacity_minutes: int
    used_minutes: int
    items: List[PlanItemOut]


class PlanOut(BaseModel):
    plan_date: str
    created_at: str
    updated_at: str
    utilization_percent: int
    tasks_without_next_step: int
    slots: List[PlanSlotOut]
    not_today: List[PlanItemOut]


def _plan_out(conn: sqlite3.Connection, plan: sqlite3.Row, current: datetime) -> dict:
    planning.sync_external_completions(conn, plan["id"])
    plan_date = date.fromisoformat(plan["plan_date"])
    rows = conn.execute(
        "SELECT i.*, t.due_on, s.communication_type AS step_type FROM daily_plan_items i "
        "LEFT JOIN tasks t ON t.id = i.task_id LEFT JOIN steps s ON s.id = i.step_id "
        "WHERE i.plan_id = ? ORDER BY i.position, i.id",
        (plan["id"],),
    ).fetchall()
    slots = {s["id"]: s for s in planning.day_slots(conn, plan_date)}
    for row in rows:  # keep slots that items still reference even if their weekdays changed
        if row["slot_id"] is not None and row["slot_id"] not in slots:
            slot = conn.execute("SELECT * FROM time_slots WHERE id = ?", (row["slot_id"],)).fetchone()
            slots[slot["id"]] = {
                "id": slot["id"], "name": slot["name"], "start_time": slot["start_time"],
                "end_time": slot["end_time"], "start": planning._minutes(slot["start_time"]),
                "end": planning._minutes(slot["end_time"]), "calls_ok": bool(slot["calls_ok"]),
            }
    util = plan["utilization_percent"]
    slot_out = {
        sid: {
            "slot_id": sid,
            "name": s["name"],
            "start_time": s["start_time"],
            "end_time": s["end_time"],
            "capacity_minutes": planning.capacity(s["end"] - s["start"], util),
            "used_minutes": 0,
            "items": [],
        }
        for sid, s in slots.items()
    }
    not_today = []
    for row in rows:
        item = {k: row[k] for k in ("id", "task_id", "task_title", "step_id", "step_text",
                                    "estimated_minutes", "status", "slot_id", "position", "due_on")}
        sid = row["slot_id"]
        # Computed from live step and slot data on every read; never stored.
        item["needs_call_friendly_slot"] = (
            sid is not None
            and row["status"] != "completed"
            and row["step_type"] is not None
            and not planning.slot_allows(row["step_type"], slots[sid])
        )
        if sid is None:
            if item["status"] != "completed":
                item["status"] = "not_today"
            not_today.append(item)
            continue
        if item["status"] == "planned" and planning.slot_expired(slots[sid], plan_date, current):
            item["status"] = "missed"
        slot_out[sid]["items"].append(item)
        slot_out[sid]["used_minutes"] += row["estimated_minutes"]
    ordered = sorted(slots.values(), key=lambda s: (s["start_time"], s["id"]))
    return {
        "plan_date": plan["plan_date"],
        "created_at": plan["created_at"],
        "updated_at": plan["updated_at"],
        "utilization_percent": util,
        "tasks_without_next_step": planning.count_without_next_step(conn, plan["plan_date"]),
        "slots": [slot_out[s["id"]] for s in ordered],
        "not_today": not_today,
    }


@router.get("/planning/settings", response_model=PlanningSettings)
def get_settings(conn: sqlite3.Connection = Depends(get_conn)):
    return {"utilization_percent": planning.get_utilization(conn)}


@router.patch("/planning/settings", response_model=PlanningSettings)
def update_settings(body: PlanningSettings, conn: sqlite3.Connection = Depends(get_conn)):
    planning.set_utilization(conn, body.utilization_percent)
    return {"utilization_percent": planning.get_utilization(conn)}


@router.get("/plans/today", response_model=PlanOut)
def today_plan(conn: sqlite3.Connection = Depends(get_conn)):
    current = planning.local_now()
    return _plan_out(conn, planning.get_or_create_today(conn, current), current)


@router.post("/plans/today/replan", response_model=PlanOut)
def replan_today(conn: sqlite3.Connection = Depends(get_conn)):
    current = planning.local_now()
    return _plan_out(conn, planning.replan(conn, current), current)


@router.post("/plans/items/{item_id}/complete", response_model=PlanOut)
def complete_item(item_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    current = planning.local_now()
    item = _item(conn, item_id)
    if item["status"] != "completed":
        if item["task_id"] is None or item["step_id"] is None:
            raise HTTPException(409, "This task or step no longer exists")
        complete_step(item["task_id"], item["step_id"], conn)
        ts = now()
        conn.execute(
            "UPDATE daily_plan_items SET status = 'completed', completed_at = ?, updated_at = ? WHERE id = ?",
            (ts, ts, item_id),
        )
    return _plan_out(conn, planning.find_plan(conn, item["plan_date"]), current)


@router.post("/plans/items/{item_id}/move", response_model=PlanOut)
def move_item(item_id: int, conn: sqlite3.Connection = Depends(get_conn)):
    current = planning.local_now()
    item = _item(conn, item_id)
    try:
        planning.move_item(conn, item, current)
    except planning.PlanError as e:
        raise HTTPException(409, str(e))
    return _plan_out(conn, planning.find_plan(conn, item["plan_date"]), current)


@router.get("/plans/{plan_date}", response_model=PlanOut)
def get_plan(
    plan_date: Annotated[str, Path(pattern=r"^\d{4}-\d{2}-\d{2}$")],
    conn: sqlite3.Connection = Depends(get_conn),
):
    try:
        requested = date.fromisoformat(plan_date)
    except ValueError:
        raise HTTPException(422, "Date must be a valid YYYY-MM-DD")
    current = planning.local_now()
    plan = planning.find_plan(conn, plan_date)
    if plan is None:
        if requested != current.date():
            raise HTTPException(404, "No plan for that date")
        plan = planning.get_or_create_today(conn, current)
    return _plan_out(conn, plan, current)


def _item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row:
    item = planning.get_item(conn, item_id)
    if item is None:
        raise HTTPException(404, "Plan item not found")
    return item

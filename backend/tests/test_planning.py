import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import pytest

from first_step import db, planning

TZ = timezone(timedelta(hours=-5))
MON = "2030-01-07"  # a Monday


@pytest.fixture
def clock(monkeypatch):
    state = {"now": datetime(2030, 1, 7, 6, 0, tzinfo=TZ)}
    monkeypatch.setattr(planning, "local_now", lambda: state["now"])

    def set_time(y=2030, mo=1, d=7, h=6, mi=0):
        state["now"] = datetime(y, mo, d, h, mi, tzinfo=TZ)

    return set_time


def slot(client, name, start, end, days=(1, 2, 3, 4, 5), calls_ok=True):
    r = client.post(
        "/api/time-slots",
        json={"name": name, "days": list(days), "start_time": start, "end_time": end, "calls_ok": calls_ok},
    )
    assert r.status_code == 201, r.text
    return r.json()


def task(client, title, step=None, minutes=None, comm=None, **extra):
    t = client.post("/api/tasks", json={"title": title, **extra}).json()
    if step:
        body = {"text": step}
        if minutes:
            body["estimated_minutes"] = minutes
        if comm:
            body["communication_type"] = comm
        t = client.post(f"/api/tasks/{t['id']}/steps", json=body).json()
    return t


def plan(client):
    r = client.get("/api/plans/today")
    assert r.status_code == 200, r.text
    return r.json()


def items(p):
    return [i for s in p["slots"] for i in s["items"]]


def texts(slot_plan):
    return [i["step_text"] for i in slot_plan["items"]]


def test_migration_5_once_and_keeps_data(tmp_path):
    conn = sqlite3.connect(tmp_path / "old.db")
    conn.executescript(f"BEGIN;{db.MIGRATIONS[0]};PRAGMA user_version = 1;COMMIT;")
    conn.execute("INSERT INTO tasks (title, created_at, updated_at) VALUES ('Old', 'x', 'x')")
    conn.commit()
    db.migrate(conn)
    db.migrate(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 7
    assert conn.execute("SELECT title FROM tasks").fetchone()[0] == "Old"
    assert conn.execute("SELECT utilization_percent FROM planning_settings").fetchone()[0] == 70
    assert conn.execute("SELECT COUNT(*) FROM planning_settings").fetchone()[0] == 1
    conn.close()


def test_settings_default_and_validation(client):
    assert client.get("/api/planning/settings").json() == {"utilization_percent": 70}
    for ok in (10, 100):
        assert client.patch("/api/planning/settings", json={"utilization_percent": ok}).status_code == 200
    assert client.get("/api/planning/settings").json() == {"utilization_percent": 100}
    for bad in (9, 101, "50", None):
        assert client.patch("/api/planning/settings", json={"utilization_percent": bad}).status_code == 422


def test_capacity_per_slot_and_weekday(client, clock):
    slot(client, "Short", "08:00", "08:30")
    slot(client, "Mid", "09:00", "10:30")
    slot(client, "Long", "13:00", "15:00")
    slot(client, "Sat", "09:00", "10:00", days=[6])
    p = plan(client)
    assert [(s["name"], s["capacity_minutes"]) for s in p["slots"]] == [
        ("Short", 21), ("Mid", 63), ("Long", 84),
    ]
    assert p["utilization_percent"] == 70


def test_priority_estimates_and_one_step_per_task(client, clock):
    slot(client, "Day", "08:00", "12:00")
    other = task(client, "Other", "other step", 5)
    client.patch(f"/api/tasks/{other['id']}", json={"status": "not_started"})
    ready = task(client, "Ready", "ready step", 5)
    client.patch(f"/api/tasks/{ready['id']}", json={"status": "ready"})
    prog = task(client, "Prog", "prog step", 5)
    client.patch(f"/api/tasks/{prog['id']}", json={"status": "in_progress"})
    task(client, "Due soon", "due step", 5, due_on="2030-01-10")
    task(client, "Overdue", "overdue step", 5, due_on="2030-01-01")
    far = task(client, "Far due", "far step", 5, due_on="2030-03-01")
    client.post(f"/api/tasks/{far['id']}/steps", json={"text": "second step"})
    p = plan(client)
    assert texts(p["slots"][0]) == [
        "overdue step", "due step", "prog step", "far step", "ready step", "other step",
    ]
    assert "second step" not in texts(p["slots"][0])


def test_estimate_fallback(client, clock):
    slot(client, "Day", "08:00", "12:00")
    task(client, "A", "own estimate", 3, estimated_minutes=20)
    task(client, "B", "task estimate", None, estimated_minutes=20)
    task(client, "C", "default estimate")
    got = {i["step_text"]: i["estimated_minutes"] for i in items(plan(client))}
    assert got == {"own estimate": 3, "task estimate": 20, "default estimate": 10}


def test_no_split_overflow_and_next_slot(client, clock):
    slot(client, "A", "08:00", "08:30")  # 21
    slot(client, "B", "09:00", "10:00")  # 42
    task(client, "T1", "fits a", 20)
    task(client, "T2", "needs b", 30)
    task(client, "T3", "too big", 43)
    task(client, "T4", "overflow", 20)
    p = plan(client)
    assert texts(p["slots"][0]) == ["fits a"]
    assert texts(p["slots"][1]) == ["needs b"]
    assert sorted(i["step_text"] for i in p["not_today"]) == ["overflow", "too big"]
    assert all(i["status"] == "not_today" and i["slot_id"] is None for i in p["not_today"])
    for s in p["slots"]:
        assert s["used_minutes"] <= s["capacity_minutes"]


def test_call_tasks_use_calls_ok_slots_only(client, clock):
    slot(client, "Quiet", "08:00", "09:00", calls_ok=False)
    slot(client, "Open", "12:00", "13:00", calls_ok=True)
    task(client, "Ring", "dial", 5, comm="phone_call")
    task(client, "Plain", "write", 5)
    p = plan(client)
    assert texts(p["slots"][0]) == ["write"]
    assert texts(p["slots"][1]) == ["dial"]
    client.patch("/api/time-slots/%d" % p["slots"][1]["slot_id"], json={"calls_ok": False})
    p = client.post("/api/plans/today/replan").json()
    assert [i["step_text"] for i in p["not_today"]] == ["dial"]


def test_eligibility_waiting_done_and_missing_steps(client, clock):
    slot(client, "Day", "08:00", "12:00")
    due = task(client, "Wait due", "due step", 5)
    client.patch(f"/api/tasks/{due['id']}", json={"status": "waiting", "follow_up_on": MON})
    future = task(client, "Wait future", "future step", 5)
    client.patch(f"/api/tasks/{future['id']}", json={"status": "waiting", "follow_up_on": "2030-01-08"})
    nodate = task(client, "Wait nodate", "nodate step", 5)
    client.patch(f"/api/tasks/{nodate['id']}", json={"status": "waiting"})
    done = task(client, "Done", "done step", 5)
    client.patch(f"/api/tasks/{done['id']}", json={"status": "done"})
    task(client, "Empty one")
    task(client, "Empty two")
    p = plan(client)
    assert texts(p["slots"][0]) == ["due step"]
    assert p["not_today"] == []
    assert p["tasks_without_next_step"] == 2


def test_first_get_generates_second_is_stable(client, clock):
    slot(client, "Day", "08:00", "12:00")
    task(client, "A", "first", 5)
    first = plan(client)
    task(client, "B", "added later", 5)
    second = plan(client)
    assert second == first
    assert client.get(f"/api/plans/{MON}").json() == first
    assert texts(first["slots"][0]) == ["first"]


def test_get_by_date_rules(client, clock):
    assert client.get("/api/plans/2030-01-06").status_code == 404
    assert client.get("/api/plans/2030-01-08").status_code == 404
    assert client.get("/api/plans/2030-02-30").status_code == 422
    assert client.get("/api/plans/nope").status_code == 422
    assert client.get(f"/api/plans/{MON}").status_code == 200


def test_concurrent_requests_create_one_plan(client, clock):
    slot(client, "Day", "08:00", "12:00")
    task(client, "A", "only once", 5)
    results = []

    def run():
        conn = db.connect()
        try:
            planning.get_or_create_today(conn, planning.local_now())
            conn.commit()
            results.append(True)
        finally:
            conn.close()

    threads = [threading.Thread(target=run) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM daily_plans").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM daily_plan_items").fetchone()[0] == 1
    conn.close()


def test_date_rollover_keeps_old_plan(client, clock):
    slot(client, "Day", "08:00", "12:00", days=[1, 2])
    task(client, "A", "step", 5)
    plan(client)
    clock(d=8)
    tuesday = plan(client)
    assert tuesday["plan_date"] == "2030-01-08"
    assert client.get(f"/api/plans/{MON}").status_code == 200


def test_past_and_active_slots(client, clock):
    slot(client, "Past", "08:00", "09:00")
    slot(client, "Active", "10:00", "12:00")  # at 11:00: 60 remaining -> 42
    slot(client, "Later", "14:00", "14:30")
    clock(h=11)
    task(client, "Big", "forty", 40)
    task(client, "Bigger", "forty-five", 45)
    p = plan(client)
    by = {s["name"]: s for s in p["slots"]}
    assert texts(by["Past"]) == []
    assert texts(by["Active"]) == ["forty"]
    assert [i["step_text"] for i in p["not_today"]] == ["forty-five"]
    clock(h=11, mi=30)  # remaining 30 -> 21: a new plan item would no longer fit
    assert plan(client) == p


def test_expired_items_show_missed(client, clock):
    slot(client, "Morning", "08:00", "09:00")
    task(client, "A", "late", 5)
    plan(client)
    clock(h=10)
    p = plan(client)
    assert p["slots"][0]["items"][0]["status"] == "missed"
    assert p["tasks_without_next_step"] == 0
    c = db.connect()
    assert c.execute("SELECT status FROM daily_plan_items").fetchone()[0] == "planned"
    c.close()


def test_done_completes_step_atomically_and_idempotent(client, clock):
    slot(client, "Day", "08:00", "12:00")
    t = task(client, "A", "one", 5)
    client.post(f"/api/tasks/{t['id']}/steps", json={"text": "two"})
    item = items(plan(client))[0]
    r = client.post(f"/api/plans/items/{item['id']}/complete")
    assert r.status_code == 200
    assert items(r.json())[0]["status"] == "completed"
    again = client.post(f"/api/plans/items/{item['id']}/complete")
    assert again.status_code == 200 and again.json() == r.json()
    got = client.get(f"/api/tasks/{t['id']}").json()
    assert [s["done"] for s in got["steps"]] == [True, False]
    assert got["status"] == "in_progress"
    c = db.connect()
    stamp = c.execute("SELECT completed_at FROM daily_plan_items").fetchone()[0]
    c.close()
    client.post(f"/api/plans/items/{item['id']}/complete")
    c = db.connect()
    assert c.execute("SELECT completed_at FROM daily_plan_items").fetchone()[0] == stamp
    c.close()
    assert [i["step_text"] for i in items(plan(client))] == ["one"]  # next step not scheduled today


def test_done_rolls_back_when_step_completion_fails(client, clock, monkeypatch):
    from first_step import plans

    slot(client, "Day", "08:00", "12:00")
    task(client, "A", "one", 5)
    item = items(plan(client))[0]

    def boom(*a):
        raise RuntimeError("boom")

    monkeypatch.setattr(plans, "complete_step", boom)
    with pytest.raises(RuntimeError):
        client.post(f"/api/plans/items/{item['id']}/complete")
    assert items(plan(client))[0]["status"] == "planned"


def test_move_next_slot_calls_capacity_and_not_today(client, clock):
    a = slot(client, "A", "08:00", "09:00")
    slot(client, "B", "10:00", "10:30", calls_ok=False)  # 21
    slot(client, "C", "12:00", "13:00")  # 42
    task(client, "Call", "dial", 5, comm="phone_call")
    task(client, "Plain", "write", 15)
    p = plan(client)
    dial = next(i for i in items(p) if i["step_text"] == "dial")
    write = next(i for i in items(p) if i["step_text"] == "write")
    assert dial["slot_id"] == a["id"] and write["slot_id"] == a["id"]
    p = client.post(f"/api/plans/items/{dial['id']}/move").json()
    by = {s["name"]: s for s in p["slots"]}
    assert texts(by["C"]) == ["dial"]  # B is not calls_ok
    p = client.post(f"/api/plans/items/{write['id']}/move").json()
    by = {s["name"]: s for s in p["slots"]}
    assert texts(by["B"]) == ["write"]
    assert texts(by["C"]) == ["dial"]
    p = client.post(f"/api/plans/items/{write['id']}/move").json()
    assert texts({s["name"]: s for s in p["slots"]}["C"]) == ["dial", "write"]
    p = client.post(f"/api/plans/items/{write['id']}/move").json()
    assert [i["step_text"] for i in p["not_today"]] == ["write"]
    t = client.get("/api/tasks").json()
    assert all(not s["done"] for x in t for s in x["steps"])


def test_move_missed_item_goes_to_later_slot(client, clock):
    slot(client, "Early", "08:00", "09:00")
    slot(client, "Late", "15:00", "16:00")
    task(client, "A", "late", 5)
    item = items(plan(client))[0]
    clock(h=10)
    p = client.post(f"/api/plans/items/{item['id']}/move").json()
    assert texts(p["slots"][1]) == ["late"] and p["slots"][1]["items"][0]["status"] == "planned"


def test_replan_preserves_completed_and_does_not_duplicate(client, clock):
    s = slot(client, "Day", "08:00", "12:00")
    t1 = task(client, "A", "a1", 5)
    client.post(f"/api/tasks/{t1['id']}/steps", json={"text": "a2", "estimated_minutes": 5})
    task(client, "B", "b1", 5)
    task(client, "C", "c1", 5)
    first = plan(client)
    a1 = next(i for i in items(first) if i["step_text"] == "a1")
    client.post(f"/api/plans/items/{a1['id']}/complete")
    p = client.post("/api/plans/today/replan").json()
    got = items(p)
    assert sorted(i["step_text"] for i in got) == ["a1", "b1", "c1"]
    assert next(i for i in got if i["step_text"] == "a1")["status"] == "completed"
    assert len({i["task_id"] for i in got}) == len(got)
    assert next(i for i in got if i["step_text"] == "a1")["id"] == a1["id"]
    assert s["id"] == p["slots"][0]["slot_id"]


def test_replan_respects_changed_slots_and_settings(client, clock):
    s = slot(client, "Day", "08:00", "09:00")
    task(client, "A", "a", 30)
    task(client, "B", "b", 30)
    p = plan(client)
    assert len(p["not_today"]) == 1 and p["slots"][0]["capacity_minutes"] == 42
    client.patch("/api/planning/settings", json={"utilization_percent": 100})
    assert plan(client) == p  # saved plan untouched
    p = client.post("/api/plans/today/replan").json()
    assert p["utilization_percent"] == 100 and p["not_today"] == []
    assert p["slots"][0]["used_minutes"] == 60
    client.patch(f"/api/time-slots/{s['id']}", json={"end_time": "08:40"})
    p = client.post("/api/plans/today/replan").json()
    assert len(items(p)) == 1 and len(p["not_today"]) == 1


def test_replan_counts_completed_minutes_and_skips_expired(client, clock):
    slot(client, "Early", "08:00", "09:00")
    slot(client, "Late", "12:00", "13:00")
    task(client, "A", "a", 30)
    task(client, "B", "b", 30)
    p = plan(client)
    a = next(i for i in items(p) if i["step_text"] == "a")
    client.post(f"/api/plans/items/{a['id']}/complete")
    clock(h=9, mi=30)
    p = client.post("/api/plans/today/replan").json()
    by = {s["name"]: s for s in p["slots"]}
    assert texts(by["Early"]) == ["a"] and texts(by["Late"]) == ["b"]


def test_deleting_task_and_slot_keeps_completed_history(client, clock):
    s = slot(client, "Day", "08:00", "12:00")
    t = task(client, "Gone", "history", 5)
    task(client, "Stays", "planned", 5)
    item = next(i for i in items(plan(client)) if i["step_text"] == "history")
    client.post(f"/api/plans/items/{item['id']}/complete")
    assert client.delete(f"/api/tasks/{t['id']}").status_code == 204
    assert client.delete(f"/api/time-slots/{s['id']}").status_code == 204
    p = plan(client)
    assert p["slots"] == []
    done = [i for i in p["not_today"] if i["status"] == "completed"]
    assert done and done[0]["task_title"] == "Gone" and done[0]["task_id"] is None


def test_step_finished_on_task_page_shows_completed(client, clock):
    slot(client, "Day", "08:00", "12:00")
    t = task(client, "A", "one", 5)
    plan(client)
    client.post(f"/api/tasks/{t['id']}/steps/{t['steps'][0]['id']}/complete")
    assert items(plan(client))[0]["status"] == "completed"


def test_errors(client, clock):
    assert client.post("/api/plans/items/999/complete").status_code == 404
    assert client.post("/api/plans/items/999/move").status_code == 404
    slot(client, "Day", "08:00", "12:00")
    task(client, "A", "one", 5)
    item = items(plan(client))[0]
    client.post(f"/api/plans/items/{item['id']}/complete")
    r = client.post(f"/api/plans/items/{item['id']}/move")
    assert r.status_code == 409 and r.json() == {"detail": "Completed items can't be moved"}
    clock(d=8)
    plan(client)
    assert client.post(f"/api/plans/items/{item['id']}/move").status_code == 409


def test_openapi_lists_endpoints(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    for path, methods in {
        "/api/planning/settings": {"get", "patch"},
        "/api/plans/today": {"get"},
        "/api/plans/{plan_date}": {"get"},
        "/api/plans/today/replan": {"post"},
        "/api/plans/items/{item_id}/complete": {"post"},
        "/api/plans/items/{item_id}/move": {"post"},
    }.items():
        assert methods <= set(paths[path])


def step_of(client, t):
    return client.get("/api/tasks").json()[[x["id"] for x in client.get("/api/tasks").json()].index(t["id"])]["steps"][0]


def test_eligibility_follows_step_type_not_task_kind(client, clock):
    slot(client, "Quiet", "08:00", "09:00", calls_ok=False)
    task(client, "Call task", "look up", 5, kind="call")
    task(client, "General phone", "ring", 5, comm="phone_call")
    task(client, "Visit", "talk at desk", 5, comm="in_person")
    p = plan(client)
    assert sorted(texts(p["slots"][0])) == ["look up", "talk at desk"]
    assert [i["step_text"] for i in p["not_today"]] == ["ring"]
    p = client.post("/api/plans/today/replan").json()
    assert sorted(texts(p["slots"][0])) == ["look up", "talk at desk"]
    assert [i["step_text"] for i in p["not_today"]] == ["ring"]


def test_move_uses_referenced_step_type_and_isolates_item(client, clock):
    slot(client, "A", "08:00", "09:00")
    slot(client, "Quiet", "10:00", "11:00", calls_ok=False)
    slot(client, "Open", "12:00", "13:00")
    t = task(client, "Mixed", "first", 5)
    other = task(client, "Other", "other", 5)
    p = plan(client)
    first = next(i for i in items(p) if i["step_text"] == "first")
    sid = step_of(client, t)["id"]
    # a new plain step becomes the task's current step; the item still references "first"
    client.post(f"/api/tasks/{t['id']}/steps", json={"text": "newer", "position": 0})
    client.patch(f"/api/tasks/{t['id']}/steps/{sid}", json={"communication_type": "phone_call"})
    p = client.post(f"/api/plans/items/{first['id']}/move").json()
    by = {s["name"]: s for s in p["slots"]}
    assert texts(by["Open"]) == ["first"] and texts(by["Quiet"]) == []
    # nothing later fits: only this item leaves the plan
    client.patch("/api/time-slots/%d" % by["Open"]["slot_id"], json={"calls_ok": False})
    before = {i["id"]: (i["slot_id"], i["position"]) for i in items(p) if i["id"] != first["id"]}
    p = client.post(f"/api/plans/items/{first['id']}/move").json()
    assert [i["step_text"] for i in p["not_today"]] == ["first"]
    assert {i["id"]: (i["slot_id"], i["position"]) for i in items(p)} == before
    assert other["id"]


def test_warning_is_computed_and_never_changes_plan(client, clock):
    s = slot(client, "Regular", "08:00", "09:00", calls_ok=False)
    t = task(client, "Errand", "ask", 5)
    item = items(plan(client))[0]
    assert item["needs_call_friendly_slot"] is False
    sid = step_of(client, t)["id"]
    client.patch(f"/api/tasks/{t['id']}/steps/{sid}", json={"communication_type": "phone_call"})
    flagged = items(plan(client))[0]
    assert flagged["needs_call_friendly_slot"] is True
    assert {k: flagged[k] for k in ("id", "slot_id", "position", "status")} == {
        k: item[k] for k in ("id", "slot_id", "position", "status")
    }
    client.patch(f"/api/tasks/{t['id']}/steps/{sid}", json={"communication_type": "none"})
    assert items(plan(client))[0]["needs_call_friendly_slot"] is False
    client.patch(f"/api/tasks/{t['id']}/steps/{sid}", json={"communication_type": "phone_call"})
    client.patch(f"/api/time-slots/{s['id']}", json={"calls_ok": True})
    assert items(plan(client))[0]["needs_call_friendly_slot"] is False
    client.patch(f"/api/time-slots/{s['id']}", json={"calls_ok": False})
    # Missed items keep the warning; Done still works on a flagged item
    clock(h=10)
    missed = items(plan(client))[0]
    assert missed["status"] == "missed" and missed["needs_call_friendly_slot"] is True
    p = client.post(f"/api/plans/items/{item['id']}/complete").json()
    done = items(p)[0]
    assert done["status"] == "completed" and done["needs_call_friendly_slot"] is False
    p = client.post("/api/plans/today/replan").json()
    assert items(p)[0]["id"] == item["id"] and items(p)[0]["status"] == "completed"


def test_warning_false_for_not_today(client, clock):
    slot(client, "Quiet", "08:00", "09:00", calls_ok=False)
    task(client, "Ring", "ring", 5, comm="phone_call")
    p = plan(client)
    assert [i["needs_call_friendly_slot"] for i in p["not_today"]] == [False]

import itertools
import sqlite3

import pytest

from first_step import tasks as tasks_module
from first_step.db import connect, db_path, migrate


def make_task(client, title="Sort the sample drawer", **extra):
    r = client.post("/api/tasks", json={"title": title, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def add_step(client, task_id, text="Open the drawer", **extra):
    r = client.post(f"/api/tasks/{task_id}/steps", json={"text": text, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def step_texts(task):
    return [s["text"] for s in task["steps"]]


@pytest.fixture
def tick(monkeypatch):
    counter = itertools.count(1)
    monkeypatch.setattr(
        tasks_module, "now", lambda: "2030-01-01T00:00:%02d.000000Z" % next(counter)
    )


# ---- create ----

def test_create_defaults_and_trim(client):
    t = make_task(client, "  Water the sample plant  ")
    assert t["title"] == "Water the sample plant"
    assert t["kind"] == "general"
    assert t["status"] == "not_started"
    assert t["steps"] == [] and t["next_step"] is None
    assert t["estimated_minutes"] is None and t["due_on"] is None
    assert t["follow_up_on"] is None and t["notes"] is None and t["completed_at"] is None
    assert t["created_at"] == t["updated_at"] and t["created_at"].endswith("Z")


@pytest.mark.parametrize("title", ["", "   ", "x" * 121])
def test_create_invalid_title(client, title):
    assert client.post("/api/tasks", json={"title": title}).status_code == 422


def test_create_missing_title_and_bad_fields(client):
    assert client.post("/api/tasks", json={}).status_code == 422
    assert client.post("/api/tasks", json={"title": "a", "kind": "email"}).status_code == 422
    assert client.post("/api/tasks", json={"title": "a", "notes": "n" * 2001}).status_code == 422


# ---- list ----

def test_list_default_excludes_done_filter_and_order(client):
    a = make_task(client, "a-not-started")
    b = make_task(client, "b-waiting")
    c = make_task(client, "c-ready")
    d = make_task(client, "d-in-progress")
    e = make_task(client, "e-done")
    f = make_task(client, "f-ready")
    client.patch(f"/api/tasks/{b['id']}", json={"status": "waiting"})
    client.patch(f"/api/tasks/{c['id']}", json={"status": "ready"})
    client.patch(f"/api/tasks/{d['id']}", json={"status": "in_progress"})
    client.patch(f"/api/tasks/{e['id']}", json={"status": "done"})
    client.patch(f"/api/tasks/{f['id']}", json={"status": "ready"})

    titles = [t["title"] for t in client.get("/api/tasks").json()]
    assert titles == ["c-ready", "f-ready", "d-in-progress", "a-not-started", "b-waiting"]

    r = client.get("/api/tasks", params=[("status", "done"), ("status", "waiting")])
    assert [t["title"] for t in r.json()] == ["b-waiting", "e-done"]
    assert client.get("/api/tasks", params={"status": "bogus"}).status_code == 422


def test_list_includes_steps_and_next_step(client):
    t = make_task(client)
    add_step(client, t["id"], "one")
    [item] = client.get("/api/tasks").json()
    assert step_texts(item) == ["one"] and item["next_step"]["text"] == "one"


# ---- get / patch / delete ----

def test_get_and_unknown_ids(client):
    t = make_task(client)
    assert client.get(f"/api/tasks/{t['id']}").json()["id"] == t["id"]
    assert client.get("/api/tasks/999").status_code == 404
    assert client.patch("/api/tasks/999", json={"title": "x"}).status_code == 404
    assert client.delete("/api/tasks/999").status_code == 404
    assert client.post("/api/tasks/999/steps", json={"text": "x"}).status_code == 404


def test_patch_fields(client):
    t = make_task(client)
    r = client.patch(
        f"/api/tasks/{t['id']}",
        json={
            "title": " New title ",
            "kind": "call",
            "estimated_minutes": 15,
            "due_on": "2031-02-03",
            "notes": "made-up note",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "New title" and body["kind"] == "call"
    assert body["estimated_minutes"] == 15 and body["due_on"] == "2031-02-03"
    assert body["notes"] == "made-up note"
    r = client.patch(f"/api/tasks/{t['id']}", json={"estimated_minutes": None, "due_on": None})
    assert r.json()["estimated_minutes"] is None and r.json()["due_on"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {"due_on": "2031-13-40"},
        {"due_on": "20310203"},
        {"due_on": "not-a-date"},
        {"estimated_minutes": 0},
        {"estimated_minutes": 481},
        {"estimated_minutes": 1.5},
        {"title": None},
        {"status": "bogus"},
    ],
)
def test_patch_invalid(client, payload):
    t = make_task(client)
    assert client.patch(f"/api/tasks/{t['id']}", json=payload).status_code == 422


def test_delete_task_removes_steps(client):
    t = make_task(client)
    add_step(client, t["id"])
    assert client.delete(f"/api/tasks/{t['id']}").status_code == 204
    assert client.get(f"/api/tasks/{t['id']}").status_code == 404
    conn = connect()
    try:
        assert conn.execute("SELECT COUNT(*) FROM steps").fetchone()[0] == 0
    finally:
        conn.close()


# ---- steps ----

def test_steps_append_insert_delete_next_step(client):
    t = make_task(client)
    tid = t["id"]
    add_step(client, tid, "b")
    add_step(client, tid, "c")
    t = add_step(client, tid, "a", position=0)
    assert step_texts(t) == ["a", "b", "c"]
    assert [s["position"] for s in t["steps"]] == [0, 1, 2]
    assert t["next_step"]["text"] == "a"

    t = add_step(client, tid, "mid", position=2)
    assert step_texts(t) == ["a", "b", "mid", "c"]

    b_id = t["steps"][1]["id"]
    assert client.delete(f"/api/tasks/{tid}/steps/{b_id}").status_code == 204
    t = client.get(f"/api/tasks/{tid}").json()
    assert step_texts(t) == ["a", "mid", "c"]
    assert [s["position"] for s in t["steps"]] == [0, 1, 2]

    r = client.post(f"/api/tasks/{tid}/steps", json={"text": "x", "position": 9})
    assert r.status_code == 422


def test_next_step_skips_done_steps(client):
    t = make_task(client)
    tid = t["id"]
    add_step(client, tid, "a")
    t = add_step(client, tid, "b")
    r = client.post(f"/api/tasks/{tid}/steps/{t['steps'][0]['id']}/complete").json()
    assert r["steps"][0]["done"] is True and r["steps"][0]["done_at"]
    assert r["next_step"]["text"] == "b"


def test_step_validation_and_patch(client):
    t = add_step(client, make_task(client)["id"], "orig")
    tid, sid = t["id"], t["steps"][0]["id"]
    for bad in ({"text": ""}, {"text": "x" * 201}, {"estimated_minutes": 500}, {"text": None}):
        assert client.patch(f"/api/tasks/{tid}/steps/{sid}", json=bad).status_code == 422
    r = client.patch(f"/api/tasks/{tid}/steps/{sid}", json={"text": " new ", "estimated_minutes": 5})
    assert r.json()["steps"][0]["text"] == "new"
    assert r.json()["steps"][0]["estimated_minutes"] == 5
    assert client.post(f"/api/tasks/{tid}/steps", json={"text": " "}).status_code == 422


def test_step_of_another_task_is_404(client):
    t1 = add_step(client, make_task(client, "one")["id"])
    t2 = make_task(client, "two")
    sid = t1["steps"][0]["id"]
    base = f"/api/tasks/{t2['id']}/steps/{sid}"
    assert client.patch(base, json={"text": "x"}).status_code == 404
    assert client.post(base + "/complete").status_code == 404
    assert client.delete(base).status_code == 404
    assert client.post(f"/api/tasks/{t1['id']}/steps/999/complete").status_code == 404


# ---- status rules ----

def test_rule1_add_step_makes_not_started_ready(client):
    t = make_task(client)
    assert add_step(client, t["id"])["status"] == "ready"
    t2 = make_task(client, "other")
    client.patch(f"/api/tasks/{t2['id']}", json={"status": "waiting"})
    assert add_step(client, t2["id"])["status"] == "waiting"


def test_rule2_complete_step_moves_ready_to_in_progress(client):
    t = add_step(client, make_task(client)["id"])
    r = client.post(f"/api/tasks/{t['id']}/steps/{t['steps'][0]['id']}/complete").json()
    assert r["status"] == "in_progress"


def test_rule3_completing_last_step_does_not_complete_task(client):
    t = add_step(client, make_task(client)["id"])
    r = client.post(f"/api/tasks/{t['id']}/steps/{t['steps'][0]['id']}/complete").json()
    assert r["next_step"] is None
    assert r["status"] == "in_progress" and r["completed_at"] is None


def test_complete_is_idempotent(client, tick):
    t = add_step(client, make_task(client)["id"])
    url = f"/api/tasks/{t['id']}/steps/{t['steps'][0]['id']}/complete"
    first = client.post(url).json()
    second = client.post(url).json()
    assert second["steps"][0]["done_at"] == first["steps"][0]["done_at"]
    assert second["updated_at"] == first["updated_at"]


def test_rule4_done_sets_and_clears_completed_at(client):
    t = make_task(client)
    done = client.patch(f"/api/tasks/{t['id']}", json={"status": "done"}).json()
    assert done["completed_at"]
    again = client.patch(f"/api/tasks/{t['id']}", json={"status": "done"}).json()
    assert again["completed_at"] == done["completed_at"]
    back = client.patch(f"/api/tasks/{t['id']}", json={"status": "in_progress"}).json()
    assert back["completed_at"] is None


def test_rule5_follow_up_only_when_waiting_and_cleared_on_leaving(client):
    t = make_task(client)
    url = f"/api/tasks/{t['id']}"
    assert client.patch(url, json={"follow_up_on": "2031-01-01"}).status_code == 422
    r = client.patch(url, json={"status": "waiting", "follow_up_on": "2031-01-01"})
    assert r.status_code == 200 and r.json()["follow_up_on"] == "2031-01-01"
    assert client.patch(url, json={"follow_up_on": "2031-02-02"}).json()["follow_up_on"] == "2031-02-02"
    assert client.patch(url, json={"status": "ready"}).json()["follow_up_on"] is None
    r = client.patch(url, json={"status": "ready", "follow_up_on": "2031-01-01"})
    assert r.status_code == 422


def test_rule6_changes_update_updated_at(client, tick):
    t = make_task(client)
    tid = t["id"]
    seen = [t["updated_at"]]

    def check(response):
        assert response.status_code in (200, 201)
        value = response.json()["updated_at"]
        assert value > seen[-1]
        seen.append(value)
        return response.json()

    check(client.patch(f"/api/tasks/{tid}", json={"title": "renamed"}))
    t = check(client.post(f"/api/tasks/{tid}/steps", json={"text": "s1"}))
    check(client.post(f"/api/tasks/{tid}/steps", json={"text": "s2"}))
    sid = t["steps"][0]["id"]
    check(client.patch(f"/api/tasks/{tid}/steps/{sid}", json={"text": "s1b"}))
    check(client.post(f"/api/tasks/{tid}/steps/{sid}/complete"))
    assert client.delete(f"/api/tasks/{tid}/steps/{sid}").status_code == 204
    assert client.get(f"/api/tasks/{tid}").json()["updated_at"] > seen[-1]


# ---- migrations / openapi ----

def test_migrations_idempotent(client):
    make_task(client)
    conn = connect()
    try:
        migrate(conn)
        migrate(conn)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
        assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 1
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        assert names.count("tasks") == 1 and names.count("steps") == 1
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_startup_twice_on_same_db(client):
    from fastapi.testclient import TestClient

    from first_step.main import app

    make_task(client)
    with TestClient(app) as again:
        assert len(again.get("/api/tasks").json()) == 1
    conn = sqlite3.connect(db_path())
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
    conn.close()


def test_openapi_has_task_paths(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    expected = {
        "/api/tasks": {"get", "post"},
        "/api/tasks/{task_id}": {"get", "patch", "delete"},
        "/api/tasks/{task_id}/steps": {"post"},
        "/api/tasks/{task_id}/steps/{step_id}": {"patch", "delete"},
        "/api/tasks/{task_id}/steps/{step_id}/complete": {"post"},
    }
    for path, methods in expected.items():
        assert methods <= set(paths[path]), path


# ---- step communication_type ----

def _tid(client):
    return client.post("/api/tasks", json={"title": "Sample task"}).json()["id"]


def test_step_communication_type_default_and_create(client):
    tid = _tid(client)
    for text, ct in (("a", None), ("b", "phone_call"), ("c", "in_person")):
        body = {"text": text} if ct is None else {"text": text, "communication_type": ct}
        assert client.post(f"/api/tasks/{tid}/steps", json=body).status_code == 201
    steps = client.get(f"/api/tasks/{tid}").json()["steps"]
    assert [s["communication_type"] for s in steps] == ["none", "phone_call", "in_person"]
    assert client.post(f"/api/tasks/{tid}/steps", json={"text": "d", "communication_type": "x"}).status_code == 422


def test_step_communication_type_patch(client):
    tid = _tid(client)
    sid = client.post(f"/api/tasks/{tid}/steps", json={"text": "a"}).json()["steps"][0]["id"]
    url = f"/api/tasks/{tid}/steps/{sid}"
    r = client.patch(url, json={"communication_type": "in_person"})
    assert r.status_code == 200 and r.json()["steps"][0]["communication_type"] == "in_person"
    assert client.patch(url, json={"text": "z"}).json()["steps"][0]["communication_type"] == "in_person"
    assert client.patch(url, json={"communication_type": "fax"}).status_code == 422
    assert client.patch(url, json={"communication_type": None}).status_code == 422
    assert client.get(f"/api/tasks/{tid}").json()["steps"][0]["communication_type"] == "in_person"


def test_step_communication_type_ownership(client):
    a, b = _tid(client), _tid(client)
    sid = client.post(f"/api/tasks/{a}/steps", json={"text": "a"}).json()["steps"][0]["id"]
    body = {"communication_type": "phone_call"}
    assert client.patch(f"/api/tasks/{b}/steps/{sid}", json=body).status_code == 404
    assert client.patch(f"/api/tasks/{a}/steps/999", json=body).status_code == 404


def test_migration_6_keeps_steps_and_is_idempotent(tmp_path):
    import sqlite3

    from first_step import db

    conn = sqlite3.connect(tmp_path / "old.db")
    conn.executescript(f"BEGIN;{db.MIGRATIONS[0]};PRAGMA user_version = 1;COMMIT;")
    for n in range(1, 5):
        conn.executescript(f"BEGIN;{db.MIGRATIONS[n]};PRAGMA user_version = {n + 1};COMMIT;")
    conn.execute("INSERT INTO tasks (title, created_at, updated_at) VALUES ('Old', 'x', 'x')")
    conn.execute("INSERT INTO steps (task_id, position, text, created_at) VALUES (1, 0, 'Old step', 'x')")
    conn.commit()
    db.migrate(conn)
    db.migrate(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
    assert conn.execute("SELECT text, communication_type FROM steps").fetchall() == [("Old step", "none")]
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE steps SET communication_type = 'fax'")
    conn.close()

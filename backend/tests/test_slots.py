import sqlite3

import pytest

from first_step import db

BASE = {"name": "Lunch", "days": [1, 2, 3], "start_time": "12:00", "end_time": "13:00", "calls_ok": True}


def make(client, **kw):
    return client.post("/api/time-slots", json={**BASE, **kw})


def test_migration_once_and_keeps_data(tmp_path):
    conn = sqlite3.connect(tmp_path / "old.db")
    conn.executescript(f"BEGIN;{db.MIGRATIONS[0]};PRAGMA user_version = 1;COMMIT;")
    conn.execute("INSERT INTO tasks (title, created_at, updated_at) VALUES ('Old', 'x', 'x')")
    conn.commit()
    db.migrate(conn)
    db.migrate(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
    assert conn.execute("SELECT title FROM tasks").fetchone()[0] == "Old"
    assert conn.execute("SELECT COUNT(*) FROM time_slots").fetchone()[0] == 0
    conn.close()


def test_crud_minutes_and_ordering(client):
    assert client.get("/api/time-slots").json() == []
    late = make(client, name="Late", days=[3, 1], start_time="18:00", end_time="19:30").json()
    early = make(client, name="Early", days=[1], start_time="07:00", end_time="07:30").json()
    sat = make(client, name="Sat", days=[6], start_time="09:00", end_time="11:00", calls_ok=False).json()
    assert late["days"] == [1, 3] and late["minutes"] == 90
    assert [s["name"] for s in client.get("/api/time-slots").json()] == ["Early", "Late", "Sat"]
    r = client.patch(f"/api/time-slots/{sat['id']}", json={"name": " Weekend ", "calls_ok": True})
    assert r.json()["name"] == "Weekend" and r.json()["calls_ok"] is True
    assert client.delete(f"/api/time-slots/{early['id']}").status_code == 204
    assert len(client.get("/api/time-slots").json()) == 2
    assert client.delete("/api/time-slots/999").status_code == 404
    assert client.patch("/api/time-slots/999", json={"name": "x"}).status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"start_time": "25:00"},
        {"start_time": "9:00"},
        {"end_time": "11:00"},
        {"end_time": "12:03"},
        {"end_time": "12:30", "start_time": "12:00", "days": []},
        {"end_time": "23:59", "start_time": "09:00"},
        {"days": []},
        {"days": [8]},
        {"days": [0]},
        {"days": [1, 1]},
        {"name": "  "},
        {"name": "x" * 41},
    ],
)
def test_validation_422(client, bad):
    assert make(client, **bad).status_code == 422


def test_calls_ok_required(client):
    body = {k: v for k, v in BASE.items() if k != "calls_ok"}
    assert client.post("/api/time-slots", json=body).status_code == 422


def test_overlap_rules(client):
    make(client)
    r = make(client, name="Clash", days=[3, 4], start_time="12:30", end_time="13:30")
    assert r.status_code == 409 and r.json() == {"detail": "Overlaps Lunch"}
    assert make(client, name="Other day", days=[4], start_time="12:00", end_time="13:00").status_code == 201
    assert make(client, name="After", start_time="13:00", end_time="14:00").status_code == 201
    third = make(client, name="Third", start_time="15:00", end_time="16:00").json()
    r = client.patch(f"/api/time-slots/{third['id']}", json={"start_time": "13:30"})
    assert r.status_code == 409 and r.json() == {"detail": "Overlaps After"}
    same = client.patch(f"/api/time-slots/{third['id']}", json={"end_time": "16:30"})
    assert same.status_code == 200
    assert client.patch(f"/api/time-slots/{third['id']}", json={"end_time": "15:00"}).status_code == 422


def test_examples(client):
    r = client.post("/api/time-slots/examples")
    assert r.status_code == 201
    assert [(s["name"], s["days"], s["calls_ok"]) for s in r.json()] == [
        ("Lunch", [1, 2, 3, 4, 5], True),
        ("Evening", [1, 2, 3, 4, 5], False),
        ("Saturday morning", [6], True),
    ]
    r = client.post("/api/time-slots/examples")
    assert r.status_code == 409 and r.json() == {"detail": "Slots already exist"}


def test_openapi_has_slot_paths(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert set(paths["/api/time-slots"]) == {"get", "post"}
    assert set(paths["/api/time-slots/{slot_id}"]) == {"patch", "delete"}
    assert "/api/time-slots/examples" in paths

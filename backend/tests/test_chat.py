import sqlite3

import pytest
from fastapi.testclient import TestClient

from first_step import db
from first_step.ai import AIConfigError, AIError, get_ai_client
from first_step.main import app


class Recorder:
    def __init__(self, fail=None):
        self.contexts = []
        self.fail = fail

    def reply(self, context):
        self.contexts.append(context)
        if self.fail:
            raise self.fail
        return "recorded reply"


@pytest.fixture
def recorder():
    rec = Recorder()
    app.dependency_overrides[get_ai_client] = lambda: rec
    yield rec
    app.dependency_overrides.clear()


def make_task(client, title="Sort the sample drawer"):
    return client.post("/api/tasks", json={"title": title}).json()


def post(client, task_id, content):
    return client.post(f"/api/tasks/{task_id}/messages", json={"content": content})


# ---- migration 2 ----

def test_migration_2_applies_once_and_keeps_old_data(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(f"BEGIN;{db.MIGRATIONS[0]};PRAGMA user_version = 1;COMMIT;")
    conn.execute(
        "INSERT INTO tasks (title, created_at, updated_at) VALUES ('Old task', 'x', 'x')"
    )
    conn.commit()
    db.migrate(conn)
    db.migrate(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
    assert conn.execute("SELECT title FROM tasks").fetchone()[0] == "Old task"
    assert conn.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 1
    conn.close()


# ---- profile ----

def test_profile_get_put_and_validation(client):
    assert client.get("/api/profile").json()["about_me"] == ""
    r = client.put("/api/profile", json={"about_me": "  Prefers short sentences.  "})
    assert r.status_code == 200
    assert r.json()["about_me"] == "Prefers short sentences."
    assert client.get("/api/profile").json()["about_me"] == "Prefers short sentences."
    assert client.put("/api/profile", json={"about_me": "x" * 4001}).status_code == 422
    assert client.put("/api/profile", json={"about_me": "x" * 4000}).status_code == 200


# ---- chat ----

def test_post_and_list_messages_in_order(client):
    t = make_task(client)
    r = post(client, t["id"], "  I found the number  ")
    assert r.status_code == 201
    body = r.json()
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == "I found the number"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["content"] == (
        "[fake] task=Sort the sample drawer; history=1; about_me=no; you said: I found the number"
    )
    post(client, t["id"], "second")
    msgs = client.get(f"/api/tasks/{t['id']}/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert "history=3" in msgs[3]["content"]


def test_chat_validation_and_unknown_task(client):
    t = make_task(client)
    assert post(client, t["id"], "   ").status_code == 422
    assert post(client, t["id"], "x" * 4001).status_code == 422
    assert post(client, 999, "hello").status_code == 404
    assert client.get("/api/tasks/999/messages").status_code == 404


def test_chats_are_isolated_per_task(client, recorder):
    a, b = make_task(client, "Task A"), make_task(client, "Task B")
    post(client, a["id"], "alpha only")
    post(client, b["id"], "beta only")
    ctx_b = recorder.contexts[-1]
    assert ctx_b.task.title == "Task B"
    assert [m.content for m in ctx_b.history] == ["beta only"]
    assert [m["content"] for m in client.get(f"/api/tasks/{b['id']}/messages").json()] == [
        "beta only",
        "recorded reply",
    ]


def test_profile_reaches_every_task(client, recorder):
    client.put("/api/profile", json={"about_me": "Made-up profile text"})
    for title in ("Task A", "Task B"):
        post(client, make_task(client, title)["id"], "hi")
    assert [c.about_me for c in recorder.contexts] == ["Made-up profile text"] * 2


def test_context_includes_task_snapshot(client, recorder):
    t = make_task(client)
    client.post(f"/api/tasks/{t['id']}/steps", json={"text": "Open it"})
    post(client, t["id"], "hi")
    task = recorder.contexts[0].task
    assert task.next_step == "Open it"
    assert [(s.text, s.done) for s in task.steps] == [("Open it", False)]


def test_history_is_capped_at_40_including_new_message(client, recorder):
    t = make_task(client)
    conn = db.connect()
    for i in range(45):
        conn.execute(
            "INSERT INTO messages (task_id, role, content, created_at) VALUES (?, ?, ?, 'x')",
            (t["id"], "user" if i % 2 == 0 else "assistant", f"old {i}"),
        )
    conn.commit()
    conn.close()
    post(client, t["id"], "newest")
    history = recorder.contexts[0].history
    assert len(history) == 40
    assert history[-1].content == "newest"
    assert history[0].content == "old 6"


@pytest.mark.parametrize("error", [AIError("secret-token-123"), RuntimeError("secret-token-123")])
def test_ai_failure_keeps_user_message_only(client, error):
    app.dependency_overrides[get_ai_client] = lambda: Recorder(fail=error)
    try:
        t = make_task(client)
        r = post(client, t["id"], "help")
        assert r.status_code == 502
        assert r.json() == {"detail": "AI reply failed"}
        assert "secret" not in r.text
        msgs = client.get(f"/api/tasks/{t['id']}/messages").json()
        assert [(m["role"], m["content"]) for m in msgs] == [("user", "help")]
    finally:
        app.dependency_overrides.clear()


def test_deleting_task_deletes_messages(client):
    t = make_task(client)
    post(client, t["id"], "hi")
    client.delete(f"/api/tasks/{t['id']}")
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    conn.close()


# ---- provider selection / openapi ----

def test_default_provider_is_fake(monkeypatch):
    monkeypatch.delenv("FIRST_STEP_AI_PROVIDER", raising=False)
    assert type(get_ai_client()).__name__ == "FakeAIClient"


def test_unknown_provider_raises_clear_error(monkeypatch):
    monkeypatch.setenv("FIRST_STEP_AI_PROVIDER", "mystery")
    with pytest.raises(AIConfigError, match="FIRST_STEP_AI_PROVIDER"):
        get_ai_client()
    with pytest.raises(AIConfigError):
        with TestClient(app):
            pass


def test_openapi_has_chat_paths(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert {"get", "put"} <= set(paths["/api/profile"])
    assert {"get", "post"} <= set(paths["/api/tasks/{task_id}/messages"])

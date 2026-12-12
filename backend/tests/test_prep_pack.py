import copy
import re
import sqlite3
import time

import pytest

from first_step import db
from first_step.ai import AIError, PrepTarget, get_ai_client, validate_prep_pack
from first_step.ai.fake import FakeAIClient
from first_step.main import app
from test_ai_copilot import make_client, make_context

GOOD = {
    "have_ready": ["Your card number"],
    "opening_line": "Hello, I would like to book a visit, please.",
    "qa": [
        {"they_ask": "What is your name?", "you_say": "My name is [your name]."},
        {"they_ask": "Which day?", "you_say": "Next Tuesday, please."},
    ],
    "backup_phrases": ["Could you repeat that, please?", "Can you spell that?"],
    "no_call_option": None,
    "glossary": [{"term": "repeat", "note_en": "say again", "note_zh": "重复"}],
}


def use(pack=None):
    f = FakeAIClient(pack=pack)
    app.dependency_overrides[get_ai_client] = lambda: f
    return f


@pytest.fixture(autouse=True)
def _clear():
    yield
    app.dependency_overrides.clear()


def comm_step(client, ctype="phone_call", title="Book a sample visit", step_text="Call the sample office"):
    tid = client.post("/api/tasks", json={"title": title}).json()["id"]
    sid = client.post(
        f"/api/tasks/{tid}/steps", json={"text": step_text, "communication_type": ctype}
    ).json()["steps"][0]["id"]
    return tid, sid


def url(tid, sid):
    return f"/api/tasks/{tid}/steps/{sid}/prep-pack"


def step_url(tid, sid):
    return f"/api/tasks/{tid}/steps/{sid}"


def pack_count():
    conn = db.connect()
    try:
        return conn.execute("SELECT COUNT(*) FROM step_prep_packs").fetchone()[0]
    finally:
        conn.close()


class HookAI(FakeAIClient):
    """Fake provider that runs a callback while 'generating', to simulate in-flight changes."""

    def __init__(self, hook):
        super().__init__()
        self.hook = hook

    def prep_pack(self, context, target):
        out = super().prep_pack(context, target)
        self.hook()
        return out


def test_migration_7_drops_old_packs_and_keeps_other_data(tmp_path):
    conn = sqlite3.connect(tmp_path / "old.db")
    conn.executescript(f"BEGIN;{db.MIGRATIONS[0]};PRAGMA user_version = 1;COMMIT;")
    for n in range(1, 6):
        conn.executescript(f"BEGIN;{db.MIGRATIONS[n]};PRAGMA user_version = {n + 1};COMMIT;")
    conn.executescript(
        """
        INSERT INTO tasks (id, title, kind, created_at, updated_at) VALUES (1, 'Old', 'call', 'x', 'x');
        INSERT INTO steps (id, task_id, position, text, created_at) VALUES (1, 1, 0, 'Old step', 'x');
        INSERT INTO messages (task_id, role, content, created_at) VALUES (1, 'user', 'Prep pack feedback: shorter', 'x');
        INSERT INTO prep_packs (task_id, content, created_at, updated_at) VALUES (1, '{}', 'x', 'x');
        UPDATE profile SET about_me = 'Sample profile';
        INSERT INTO time_slots (name, days, start_time, end_time, calls_ok, created_at, updated_at)
            VALUES ('Sample slot', 'mon', '09:00', '10:00', 1, 'x', 'x');
        INSERT INTO daily_plans (plan_date, created_at, updated_at) VALUES ('2030-01-01', 'x', 'x');
        """
    )
    conn.commit()
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
    db.migrate(conn)
    db.migrate(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 7
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "prep_packs" not in tables and "step_prep_packs" in tables
    assert conn.execute("SELECT COUNT(*) FROM step_prep_packs").fetchone()[0] == 0
    assert conn.execute("SELECT title, kind FROM tasks").fetchone() == ("Old", "call")
    assert conn.execute("SELECT text, communication_type, communication_revision FROM steps").fetchone() == (
        "Old step", "none", 0,
    )
    assert conn.execute("SELECT content FROM messages").fetchone()[0] == "Prep pack feedback: shorter"
    assert conn.execute("SELECT about_me FROM profile").fetchone()[0] == "Sample profile"
    assert conn.execute("SELECT COUNT(*) FROM time_slots").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM daily_plans").fetchone()[0] == 1
    conn.close()


def test_startup_twice_on_migrated_db(client):
    from fastapi.testclient import TestClient

    from first_step.main import app as the_app

    with TestClient(the_app) as again:
        assert again.get("/api/health").json()["database"] == "ok"


def test_get_404_create_get_and_reuse(client):
    f = use()
    tid, sid = comm_step(client)
    r = client.get(url(tid, sid))
    assert r.status_code == 404 and r.json() == {"detail": "No prep pack"}
    created = client.post(url(tid, sid))
    assert created.status_code == 200 and created.json()["communication_type"] == "phone_call"
    assert client.get(url(tid, sid)).json() == created.json()
    assert created.json()["opening_line"] == "Hello, I am calling about Call the sample office."
    assert len(f.targets) == 1
    # A normal request reuses the saved pack without another AI call.
    assert client.post(url(tid, sid)).json() == created.json()
    assert client.post(url(tid, sid), json={"feedback": "ignored", "regenerate": False}).json() == created.json()
    assert len(f.targets) == 1


def test_get_never_calls_ai(client):
    f = use()
    tid, sid = comm_step(client)
    client.get(url(tid, sid))
    assert f.targets == []


def test_in_person_generation_gets_step_and_channel(client):
    f = use()
    tid, sid = comm_step(client, "in_person", step_text="Ask at the sample desk")
    out = client.post(url(tid, sid)).json()
    assert out["communication_type"] == "in_person"
    assert out["opening_line"] == "Hello, I am here about Ask at the sample desk."
    assert out["no_call_option"] is None
    assert (f.targets[0].step_text, f.targets[0].communication_type) == ("Ask at the sample desk", "in_person")


def test_in_person_pack_drops_no_call_option(client):
    use({**GOOD, "no_call_option": "Book online."})
    tid, sid = comm_step(client, "in_person")
    assert client.post(url(tid, sid)).json()["no_call_option"] is None
    tid, sid = comm_step(client, "phone_call")
    assert client.post(url(tid, sid)).json()["no_call_option"] == "Book online."


def test_regenerate_replaces_pack(client):
    use()
    tid, sid = comm_step(client)
    first = client.post(url(tid, sid)).json()
    use(GOOD)
    time.sleep(0.01)
    again = client.post(url(tid, sid), json={"regenerate": True}).json()
    assert again["opening_line"] == GOOD["opening_line"]
    assert again["created_at"] == first["created_at"]
    assert again["updated_at"] > first["updated_at"]
    assert client.get(url(tid, sid)).json() == again


def test_rejected_without_ai_call(client):
    f = use()
    tid, sid = comm_step(client)
    other_task, _ = comm_step(client, title="Other sample task")
    none_sid = client.post(f"/api/tasks/{tid}/steps", json={"text": "Look it up"}).json()["steps"][-1]["id"]
    for method in (client.get, client.post):
        assert method(url(999, sid)).status_code == 404
        assert method(url(tid, 999)).status_code == 404
        assert method(url(other_task, sid)).status_code == 404  # step belongs to another task
        r = method(url(tid, none_sid))  # not the current step
        assert r.status_code == 409
    # type none
    t2 = client.post("/api/tasks", json={"title": "Plain sample"}).json()["id"]
    s2 = client.post(f"/api/tasks/{t2}/steps", json={"text": "Think"}).json()["steps"][0]["id"]
    assert client.post(url(t2, s2)).status_code == 409 and client.get(url(t2, s2)).status_code == 409
    # finished step
    client.post(f"/api/tasks/{tid}/steps/{sid}/complete")
    assert client.post(url(tid, sid)).status_code == 409
    assert f.targets == []


def test_type_change_deletes_only_that_steps_pack(client):
    use()
    tid, sid = comm_step(client)
    other_tid, other_sid = comm_step(client, "in_person", title="Other sample task")
    client.post(url(tid, sid))
    client.post(url(other_tid, other_sid))
    assert pack_count() == 2
    client.patch(step_url(tid, sid), json={"communication_type": "phone_call"})
    client.patch(step_url(tid, sid), json={"text": "Call the other sample office"})
    assert pack_count() == 2  # same type, other field: kept
    client.patch(step_url(tid, sid), json={"communication_type": "in_person"})
    assert pack_count() == 1
    assert client.get(url(other_tid, other_sid)).status_code == 200
    # Switching back does not restore anything.
    client.patch(step_url(tid, sid), json={"communication_type": "phone_call"})
    assert client.get(url(tid, sid)).status_code == 404
    client.post(url(tid, sid))
    client.patch(step_url(tid, sid), json={"communication_type": "none"})
    assert pack_count() == 1


def test_deleting_step_or_task_deletes_pack(client):
    use()
    tid, sid = comm_step(client)
    t2, s2 = comm_step(client, title="Second sample task")
    client.post(url(tid, sid))
    client.post(url(t2, s2))
    client.delete(step_url(tid, sid))
    assert pack_count() == 1
    client.delete(f"/api/tasks/{t2}")
    assert pack_count() == 0


def test_in_flight_type_change_discards_result(client):
    tid, sid = comm_step(client)
    app.dependency_overrides[get_ai_client] = lambda: HookAI(
        lambda: client.patch(step_url(tid, sid), json={"communication_type": "in_person"})
    )
    r = client.post(url(tid, sid))
    assert r.status_code == 409
    assert pack_count() == 0


def test_in_flight_change_away_and_back_discards_result(client):
    tid, sid = comm_step(client)

    def flip():
        client.patch(step_url(tid, sid), json={"communication_type": "in_person"})
        client.patch(step_url(tid, sid), json={"communication_type": "phone_call"})

    app.dependency_overrides[get_ai_client] = lambda: HookAI(flip)
    assert client.post(url(tid, sid)).status_code == 409
    assert pack_count() == 0
    use()
    assert client.post(url(tid, sid)).status_code == 200


def test_in_flight_step_advance_discards_result(client):
    tid, sid = comm_step(client)
    app.dependency_overrides[get_ai_client] = lambda: HookAI(
        lambda: client.post(f"/api/tasks/{tid}/steps/{sid}/complete")
    )
    assert client.post(url(tid, sid)).status_code == 409
    assert pack_count() == 0


def test_in_flight_regenerate_keeps_old_pack_when_stale(client):
    use()
    tid, sid = comm_step(client)
    old = client.post(url(tid, sid)).json()
    app.dependency_overrides[get_ai_client] = lambda: HookAI(
        lambda: client.post(f"/api/tasks/{tid}/steps/{sid}/complete")
    )
    assert client.post(url(tid, sid), json={"regenerate": True}).status_code == 409
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM step_prep_packs").fetchone()[0] == 1
    conn.close()
    assert old["opening_line"]


def mutate(fn):
    pack = copy.deepcopy(GOOD)
    fn(pack)
    return pack


INVALID = {
    "PrepQaCount": mutate(lambda p: p.update(qa=p["qa"][:1])),
    "PrepOpeningMissing": mutate(lambda p: p.pop("opening_line")),
    "PrepOpeningTooLong": mutate(lambda p: p.update(opening_line="x" * 301)),
    "PrepGlossaryNoteZhMissing": mutate(lambda p: p["glossary"][0].pop("note_zh")),
    "PrepBackupCount": mutate(lambda p: p.update(backup_phrases=["only one"])),
    "PrepHaveReadyCount": mutate(lambda p: p.update(have_ready=["a"] * 7)),
    "PrepQaYouSayTooLong": mutate(lambda p: p["qa"][0].update(you_say="y" * 301)),
    "PrepNoCallOptionTooLong": mutate(lambda p: p.update(no_call_option="n" * 301)),
    "PrepGlossaryCount": mutate(lambda p: p.update(glossary=[GOOD["glossary"][0]] * 7)),
    "PrepNotObject": ["nope"],
}


@pytest.mark.parametrize("reason", INVALID)
def test_invalid_pack_gives_reason_502_and_keeps_existing(client, reason):
    use(GOOD)
    tid, sid = comm_step(client)
    before = client.post(url(tid, sid)).json()
    use(INVALID[reason])
    r = client.post(url(tid, sid), json={"regenerate": True})
    assert r.status_code == 502 and r.json() == {"detail": "AI prep pack failed"}
    assert client.get(url(tid, sid)).json() == before
    with pytest.raises(AIError) as e:
        validate_prep_pack(INVALID[reason])
    assert str(e.value) == reason


def test_invalid_first_generation_saves_nothing(client):
    use(INVALID["PrepQaCount"])
    tid, sid = comm_step(client)
    assert client.post(url(tid, sid)).status_code == 502
    assert client.get(url(tid, sid)).status_code == 404
    assert pack_count() == 0


def test_glossary_drops_missing_terms_and_duplicates():
    pack = mutate(
        lambda p: p.update(
            glossary=[
                {"term": "Repeat", "note_en": "first", "note_zh": "一"},
                {"term": "repeat", "note_en": "second", "note_zh": "二"},
                {"term": "absent word", "note_en": "n", "note_zh": "无"},
            ]
        )
    )
    out = validate_prep_pack(pack)
    assert [(g.term, g.note_en) for g in out.glossary] == [("Repeat", "first")]


def test_context_has_only_this_tasks_messages(client):
    fake = use()
    a, _ = comm_step(client, title="Task Alpha")
    b, sb = comm_step(client, title="Task Beta")
    client.post(f"/api/tasks/{a}/messages", json={"content": "alpha-only note"})
    client.post(url(b, sb))
    ctx = fake.contexts[-1]
    assert ctx.task.title == "Task Beta"
    assert all("alpha" not in m.content.lower() for m in ctx.history)


def test_failure_warning_has_reason_but_no_pack_text(client, caplog):
    pack = mutate(lambda p: p.update(opening_line="Zorblax opening", qa=p["qa"][:1]))
    use(pack)
    tid, sid = comm_step(client)
    with caplog.at_level("INFO"):
        client.post(url(tid, sid))
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1 and "PrepQaCount" in warnings[0] and "opening_line" in warnings[0]
    assert "Zorblax" not in caplog.text and "Could you repeat" not in caplog.text


# ---- Copilot provider (SDK mocked) ----
def test_copilot_prep_pack_uses_prompt_and_strips_fences():
    import json

    from first_step.ai.copilot import load_prompt

    ai, log = make_client(content="```json\n" + json.dumps(GOOD) + "\n```")
    assert ai.prep_pack(make_context(), PrepTarget("Call the sample office", "phone_call")) == GOOD
    assert log["configs"][0]["system_message"]["content"] == load_prompt("prep_pack.md")
    assert "## Conversation to prepare\nStep: Call the sample office\nCommunication type: phone_call" in log["prompts"][0]
    assert log["clients_started"] == log["clients_stopped"] == log["closed_sessions"] == 1


@pytest.mark.parametrize("text", ["nope", "[1, 2]"])
def test_copilot_prep_pack_bad_json(text):
    ai, _ = make_client(content=text)
    with pytest.raises(AIError):
        ai.prep_pack(make_context(), PrepTarget("Call the sample office", "phone_call"))


def test_copilot_prep_pack_timeout():
    ai, _ = make_client(timeout=0.05, delay=5, content="{}")
    with pytest.raises(AIError):
        ai.prep_pack(make_context(), PrepTarget("Call the sample office", "phone_call"))


def test_prompt_is_scenario_neutral_with_three_valid_examples():
    import json

    from first_step.ai.copilot import load_prompt

    text = load_prompt("prep_pack.md")
    for word in ["GOAL", "VERIFY", "DETAILS", "CONFIRM", "Never assume", "Prep pack feedback:",
                 "At most 6", "square brackets", "slowly", "spell", "Let me confirm"]:
        assert word in text
    for word in ["date of birth", "patient", "doctor", "medical"]:
        assert word not in text.lower()
    examples = re.findall(r"```json\n(.*?)\n```", text, re.S)
    assert len(examples) == 3
    for word in ["phone_call", "in_person", "Conversation to prepare", "Do NOT write it as a phone script"]:
        assert word in text
    for raw in examples:
        ex = json.loads(raw)
        validate_prep_pack(ex)
        assert len(ex["backup_phrases"]) >= 4
        assert ex["qa"][-1]["you_say"].startswith("Let me confirm")


def test_glossary_6_ok_7_fails_and_qa_8_ok_9_fails():
    terms = [f"word{i}" for i in range(7)]
    base = copy.deepcopy(GOOD)
    base["opening_line"] = " ".join(terms)
    gl = [{"term": t, "note_en": "n", "note_zh": "z"} for t in terms]
    ok = {**base, "glossary": gl[:6]}
    assert len(validate_prep_pack(ok).glossary) == 6
    with pytest.raises(AIError) as e:
        validate_prep_pack({**base, "glossary": gl})
    assert str(e.value) == "PrepGlossaryCount"
    q = GOOD["qa"][0]
    assert len(validate_prep_pack({**GOOD, "qa": [q] * 8}).qa) == 8
    with pytest.raises(AIError) as e:
        validate_prep_pack({**GOOD, "qa": [q] * 9})
    assert str(e.value) == "PrepQaCount"


def test_openapi_has_prep_paths(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert set(paths["/api/tasks/{task_id}/steps/{step_id}/prep-pack"]) == {"get", "post"}
    assert "/api/tasks/{task_id}/prep-pack" not in paths


def feedback_msgs(client, tid):
    return [m["content"] for m in client.get(f"/api/tasks/{tid}/messages").json() if m["role"] == "user"]


def history(f):
    return [m.content for m in f.contexts[-1].history]


def test_feedback_saved_scoped_and_in_context(client):
    f = use()
    tid, sid = comm_step(client)
    assert client.post(url(tid, sid), json={"feedback": "  add a price question "}).status_code == 200
    assert feedback_msgs(client, tid) == ["Prep pack feedback [step %d, revision 0]: add a price question" % sid]
    assert f.contexts[-1].history[-1].content == "Prep pack feedback: add a price question"


def test_feedback_kept_when_generation_fails(client):
    use(GOOD)
    tid, sid = comm_step(client)
    before = client.post(url(tid, sid)).json()
    use(INVALID["PrepQaCount"])
    r = client.post(url(tid, sid), json={"feedback": "shorter", "regenerate": True})
    assert r.status_code == 502
    assert len(feedback_msgs(client, tid)) == 1 and "shorter" in feedback_msgs(client, tid)[0]
    assert client.get(url(tid, sid)).json() == before


def test_feedback_is_not_used_for_another_step_or_earlier_channel(client):
    f = use()
    tid, s1 = comm_step(client, step_text="First sample call")
    s2 = client.post(
        f"/api/tasks/{tid}/steps", json={"text": "Second sample call", "communication_type": "phone_call"}
    ).json()["steps"][-1]["id"]
    client.post(url(tid, s1), json={"feedback": "only for the first step"})
    client.post(f"/api/tasks/{tid}/steps/{s1}/complete")
    client.post(url(tid, s2))
    assert not any("only for the first step" in h for h in history(f))

    # An earlier channel's feedback is ignored after the type changed back and forth.
    client.post(url(tid, s2), json={"feedback": "phone wording", "regenerate": True})
    assert "Prep pack feedback: phone wording" in history(f)
    client.patch(step_url(tid, s2), json={"communication_type": "in_person"})
    client.patch(step_url(tid, s2), json={"communication_type": "phone_call"})
    client.post(url(tid, s2))
    assert not any("phone wording" in h for h in history(f))
    client.post(url(tid, s2), json={"feedback": "newer wording", "regenerate": True})
    assert "Prep pack feedback: newer wording" in history(f)


def test_feedback_validation_and_empty(client):
    use()
    tid, sid = comm_step(client)
    assert client.post(url(tid, sid), json={"feedback": "x" * 501}).status_code == 422
    assert client.post(url(tid, sid), json={"regenerate": "maybe"}).status_code == 422
    assert client.post(url(tid, sid), json={"feedback": "   ", "regenerate": True}).status_code == 200
    assert client.post(url(tid, sid), json={"feedback": None, "regenerate": True}).status_code == 200
    assert client.post(url(tid, sid)).status_code == 200
    assert feedback_msgs(client, tid) == []

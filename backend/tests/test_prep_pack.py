import copy
import re
import sqlite3
import time

import pytest

from first_step import db
from first_step.ai import AIError, get_ai_client, validate_prep_pack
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


def call_task(client, title="Book a sample visit", kind="call"):
    tid = client.post("/api/tasks", json={"title": title}).json()["id"]
    if kind != "general":
        client.patch(f"/api/tasks/{tid}", json={"kind": kind})
    return tid


def url(tid):
    return f"/api/tasks/{tid}/prep-pack"


def test_migration_3_once_and_keeps_data(tmp_path):
    conn = sqlite3.connect(tmp_path / "old.db")
    conn.executescript(f"BEGIN;{db.MIGRATIONS[0]};PRAGMA user_version = 1;COMMIT;")
    conn.execute("INSERT INTO tasks (title, created_at, updated_at) VALUES ('Old', 'x', 'x')")
    conn.commit()
    db.migrate(conn)
    db.migrate(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
    assert conn.execute("SELECT title FROM tasks").fetchone()[0] == "Old"
    assert conn.execute("SELECT COUNT(*) FROM prep_packs").fetchone()[0] == 0
    conn.close()


def test_get_404_create_get_and_replace(client):
    use()
    tid = call_task(client)
    r = client.get(url(tid))
    assert r.status_code == 404 and r.json() == {"detail": "No prep pack"}
    created = client.post(url(tid))
    assert created.status_code == 200
    assert client.get(url(tid)).json() == created.json()
    assert created.json()["opening_line"].startswith("Hello, I am calling about Book a sample visit")
    use(GOOD)
    time.sleep(0.01)
    again = client.post(url(tid)).json()
    assert again["opening_line"] == GOOD["opening_line"]
    assert again["created_at"] == created.json()["created_at"]
    assert again["updated_at"] > created.json()["updated_at"]
    assert client.get(url(tid)).json() == again


def test_409_for_general_and_404_unknown(client):
    use()
    tid = call_task(client, kind="general")
    r = client.post(url(tid))
    assert r.status_code == 409 and r.json() == {"detail": "Prep packs are for call tasks"}
    assert client.get(url(999)).status_code == 404
    assert client.post(url(999)).status_code == 404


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
    tid = call_task(client)
    before = client.post(url(tid)).json()
    use(INVALID[reason])
    r = client.post(url(tid))
    assert r.status_code == 502 and r.json() == {"detail": "AI prep pack failed"}
    assert client.get(url(tid)).json() == before
    with pytest.raises(AIError) as e:
        validate_prep_pack(INVALID[reason])
    assert str(e.value) == reason


def test_invalid_first_generation_saves_nothing(client):
    use(INVALID["PrepQaCount"])
    tid = call_task(client)
    assert client.post(url(tid)).status_code == 502
    assert client.get(url(tid)).status_code == 404
    assert client.get(f"/api/tasks/{tid}").json()["has_prep_pack"] is False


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


def test_has_prep_pack_flag_and_kind_change_keeps_pack(client):
    use()
    tid = call_task(client)
    other = call_task(client, "Other sample task")
    assert client.get(f"/api/tasks/{tid}").json()["has_prep_pack"] is False
    client.post(url(tid))
    assert client.get(f"/api/tasks/{tid}").json()["has_prep_pack"] is True
    flags = {t["id"]: t["has_prep_pack"] for t in client.get("/api/tasks").json()}
    assert flags == {tid: True, other: False}
    client.patch(f"/api/tasks/{tid}", json={"kind": "general"})
    assert client.get(f"/api/tasks/{tid}").json()["has_prep_pack"] is True
    assert client.get(url(tid)).status_code == 200


def test_deleting_task_deletes_pack(client, tmp_path):
    use()
    tid = call_task(client)
    client.post(url(tid))
    client.delete(f"/api/tasks/{tid}")
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM prep_packs").fetchone()[0] == 0
    conn.close()


def test_context_has_only_this_tasks_messages(client):
    fake = use()
    a, b = call_task(client, "Task Alpha"), call_task(client, "Task Beta")
    client.post(f"/api/tasks/{a}/messages", json={"content": "alpha-only note"})
    client.post(url(b))
    ctx = fake.contexts[-1]
    assert ctx.task.title == "Task Beta"
    assert all("alpha" not in m.content.lower() for m in ctx.history)


def test_failure_warning_has_reason_but_no_pack_text(client, caplog):
    pack = mutate(lambda p: p.update(opening_line="Zorblax opening", qa=p["qa"][:1]))
    use(pack)
    tid = call_task(client)
    with caplog.at_level("INFO"):
        client.post(url(tid))
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1 and "PrepQaCount" in warnings[0] and "opening_line" in warnings[0]
    assert "Zorblax" not in caplog.text and "Could you repeat" not in caplog.text


# ---- Copilot provider (SDK mocked) ----
def test_copilot_prep_pack_uses_prompt_and_strips_fences():
    import json

    from first_step.ai.copilot import load_prompt

    ai, log = make_client(content="```json\n" + json.dumps(GOOD) + "\n```")
    assert ai.prep_pack(make_context()) == GOOD
    assert log["configs"][0]["system_message"]["content"] == load_prompt("prep_pack.md")
    assert log["clients_started"] == log["clients_stopped"] == log["closed_sessions"] == 1


@pytest.mark.parametrize("text", ["nope", "[1, 2]"])
def test_copilot_prep_pack_bad_json(text):
    ai, _ = make_client(content=text)
    with pytest.raises(AIError):
        ai.prep_pack(make_context())


def test_copilot_prep_pack_timeout():
    ai, _ = make_client(timeout=0.05, delay=5, content="{}")
    with pytest.raises(AIError):
        ai.prep_pack(make_context())


def test_prompt_is_scenario_neutral_with_two_valid_examples():
    import json

    from first_step.ai.copilot import load_prompt

    text = load_prompt("prep_pack.md")
    for word in ["GOAL", "VERIFY", "DETAILS", "CONFIRM", "Never assume", "Prep pack feedback:",
                 "At most 6", "square brackets", "slowly", "spell", "Let me confirm"]:
        assert word in text
    for word in ["date of birth", "patient", "doctor", "medical"]:
        assert word not in text.lower()
    examples = re.findall(r"```json\n(.*?)\n```", text, re.S)
    assert len(examples) == 2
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
    assert set(paths["/api/tasks/{task_id}/prep-pack"]) == {"get", "post"}


def feedback_msgs(client, tid):
    return [m["content"] for m in client.get(f"/api/tasks/{tid}/messages").json() if m["role"] == "user"]


def test_feedback_saved_and_in_context(client):
    f = use()
    tid = call_task(client)
    assert client.post(url(tid), json={"feedback": "  add a price question "}).status_code == 200
    assert feedback_msgs(client, tid) == ["Prep pack feedback: add a price question"]
    assert f.contexts[-1].history[-1].content == "Prep pack feedback: add a price question"


def test_feedback_kept_when_generation_fails(client):
    use(GOOD)
    tid = call_task(client)
    before = client.post(url(tid)).json()
    use(INVALID["PrepQaCount"])
    r = client.post(url(tid), json={"feedback": "shorter"})
    assert r.status_code == 502
    assert feedback_msgs(client, tid) == ["Prep pack feedback: shorter"]
    assert client.get(url(tid)).json() == before


def test_feedback_validation_and_empty(client):
    use()
    tid = call_task(client)
    assert client.post(url(tid), json={"feedback": "x" * 501}).status_code == 422
    assert client.post(url(tid), json={"feedback": "   "}).status_code == 200
    assert client.post(url(tid), json={"feedback": None}).status_code == 200
    assert client.post(url(tid)).status_code == 200
    assert feedback_msgs(client, tid) == []

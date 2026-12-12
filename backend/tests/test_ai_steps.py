import pytest

from first_step.ai import AIError, StepSuggestion, get_ai_client
from first_step.ai.fake import FakeAIClient
from first_step.main import app
from test_ai_copilot import make_client, make_context


@pytest.fixture
def fake():
    f = FakeAIClient()
    app.dependency_overrides[get_ai_client] = lambda: f
    yield f
    app.dependency_overrides.clear()


def use(suggestions):
    f = FakeAIClient(suggestions=suggestions)
    app.dependency_overrides[get_ai_client] = lambda: f
    return f


def task(client, title="Sort the sample drawer"):
    return client.post("/api/tasks", json={"title": title}).json()["id"]


def msgs(client, tid):
    return client.get(f"/api/tasks/{tid}/messages").json()


def S(text="Do a thing", minutes=2):
    return StepSuggestion(text, minutes, "none")


def test_first_step_adds_steps_and_message(client, fake):
    tid = task(client)
    r = client.post(f"/api/tasks/{tid}/ai/first-step")
    assert r.status_code == 200
    body = r.json()
    assert [s["text"] for s in body["steps"]] == [f"[fake] Step {i} for Sort the sample drawer" for i in (1, 2, 3)]
    assert [s["position"] for s in body["steps"]] == [0, 1, 2]
    assert body["status"] == "ready"
    assert body["next_step"]["text"].startswith("[fake] Step 1")
    m = msgs(client, tid)
    assert len(m) == 1 and m[0]["role"] == "assistant"
    assert m[0]["content"].startswith("Added steps:\n1. [fake] Step 1 for Sort the sample drawer (~2 min)\n2.")
    assert m[0]["content"].endswith("3. [fake] Step 3 for Sort the sample drawer")


def test_first_step_conflict_then_allowed_when_all_done(client, fake):
    tid = task(client)
    sid = client.post(f"/api/tasks/{tid}/steps", json={"text": "Open box"}).json()["steps"][0]["id"]
    r = client.post(f"/api/tasks/{tid}/ai/first-step")
    assert r.status_code == 409 and r.json() == {"detail": "Task already has a next step"}
    client.post(f"/api/tasks/{tid}/steps/{sid}/complete")
    r = client.post(f"/api/tasks/{tid}/ai/first-step")
    assert r.status_code == 200
    assert [s["position"] for s in r.json()["steps"]] == [0, 1, 2, 3]
    assert r.json()["next_step"]["id"] != sid


def test_smaller_inserts_before_current(client, fake):
    tid = task(client)
    client.post(f"/api/tasks/{tid}/steps", json={"text": "Done one"})
    t = client.post(f"/api/tasks/{tid}/steps", json={"text": "Hard step"}).json()
    client.post(f"/api/tasks/{tid}/steps", json={"text": "Last step"})
    client.post(f"/api/tasks/{tid}/steps/{t['steps'][0]['id']}/complete")
    r = client.post(f"/api/tasks/{tid}/ai/smaller")
    assert r.status_code == 200
    body = r.json()
    assert [s["text"] for s in body["steps"]] == [
        "Done one", "[fake] Smaller: Hard step", "Hard step", "Last step",
    ]
    assert [s["position"] for s in body["steps"]] == [0, 1, 2, 3]
    assert body["next_step"]["text"] == "[fake] Smaller: Hard step"
    m = msgs(client, tid)
    assert m[-1]["content"] == "Made it smaller: [fake] Smaller: Hard step (~1 min)"


def test_smaller_conflict_without_current_step(client, fake):
    tid = task(client)
    r = client.post(f"/api/tasks/{tid}/ai/smaller")
    assert r.status_code == 409 and r.json() == {"detail": "No current step"}


def test_unknown_task_404(client, fake):
    assert client.post("/api/tasks/999/ai/first-step").status_code == 404
    assert client.post("/api/tasks/999/ai/smaller").status_code == 404


INVALID_FIRST = {
    "too few": [S()],
    "too many": [S(f"s{i}") for i in range(5)],
    "first too long": [S("a", 6), S("b")],
    "first no minutes": [S("a", None), S("b")],
    "empty text": [S("  "), S("b")],
    "long text": [S("x" * 201), S("b")],
    "minutes range": [S("a", 2), S("b", 481)],
    "not a list": "oops",
}


@pytest.mark.parametrize("name", INVALID_FIRST)
def test_invalid_first_changes_nothing(client, name):
    tid = task(client)
    use(INVALID_FIRST[name])
    try:
        r = client.post(f"/api/tasks/{tid}/ai/first-step")
        assert r.status_code == 502 and r.json() == {"detail": "AI suggestion failed"}
        t = client.get(f"/api/tasks/{tid}").json()
        assert t["steps"] == [] and t["status"] == "not_started"
        assert msgs(client, tid) == []
    finally:
        app.dependency_overrides.clear()


INVALID_SMALLER = {
    "two": [S("a"), S("b")],
    "same as current": [S("  hard STEP ")],
    "over 5": [S("a", 6)],
    "empty": [S("")],
}


@pytest.mark.parametrize("name", INVALID_SMALLER)
def test_invalid_smaller_changes_nothing(client, name):
    tid = task(client)
    client.post(f"/api/tasks/{tid}/steps", json={"text": "Hard step"})
    use(INVALID_SMALLER[name])
    try:
        r = client.post(f"/api/tasks/{tid}/ai/smaller")
        assert r.status_code == 502
        assert len(client.get(f"/api/tasks/{tid}").json()["steps"]) == 1
        assert msgs(client, tid) == []
    finally:
        app.dependency_overrides.clear()


def test_provider_exception_gives_502(client):
    class Boom:
        def suggest_steps(self, context, mode):
            raise RuntimeError("secret details")

    app.dependency_overrides[get_ai_client] = lambda: Boom()
    try:
        tid = task(client)
        r = client.post(f"/api/tasks/{tid}/ai/first-step")
        assert r.status_code == 502 and "secret" not in r.text
    finally:
        app.dependency_overrides.clear()


def test_suggest_context_has_only_this_tasks_messages(client, fake):
    a, b = task(client, "Task Alpha"), task(client, "Task Beta")
    client.post(f"/api/tasks/{a}/messages", json={"content": "alpha-only note"})
    client.post(f"/api/tasks/{b}/ai/first-step")
    ctx = fake.contexts[-1]
    assert ctx.task.title == "Task Beta"
    assert all("alpha" not in m.content.lower() for m in ctx.history)


def json_reply(text):
    return make_client(content=text)


def test_copilot_parses_json_and_fenced_json():
    body = (
        '{"steps": [{"text": "Find the form", "estimated_minutes": 3, "communication_type": "none"}, '
        '{"text": "Fill it", "communication_type": "phone_call"}]}'
    )
    for text in (body, f"```json\n{body}\n```"):
        ai, _ = json_reply(text)
        got = ai.suggest_steps(make_context(), "first")
        assert got == [StepSuggestion("Find the form", 3, "none"), StepSuggestion("Fill it", None, "phone_call")]


@pytest.mark.parametrize("text", ["not json", '{"steps": "x"}', '{"nope": []}', '{"steps": [{"minutes": 1}]}'])
def test_copilot_bad_json_raises_ai_error(text):
    ai, _ = json_reply(text)
    with pytest.raises(AIError):
        ai.suggest_steps(make_context(), "first")


def test_copilot_bad_json_gives_502_and_changes_nothing(client):
    ai, _ = json_reply("nonsense")
    app.dependency_overrides[get_ai_client] = lambda: ai
    try:
        tid = task(client)
        assert client.post(f"/api/tasks/{tid}/ai/first-step").status_code == 502
        assert client.get(f"/api/tasks/{tid}").json()["steps"] == []
    finally:
        app.dependency_overrides.clear()


def test_copilot_uses_prompt_file_per_mode_and_fresh_sessions():
    from first_step.ai.copilot import load_prompt

    ai, log = json_reply('{"steps": [{"text": "a", "estimated_minutes": 1, "communication_type": "none"}]}')
    ai.suggest_steps(make_context(), "first")
    ai.suggest_steps(make_context(), "smaller")
    assert log["configs"][0]["system_message"]["content"] == load_prompt("steps_first.md")
    assert log["configs"][1]["system_message"]["content"] == load_prompt("steps_smaller.md")
    assert log["clients_started"] == log["clients_stopped"] == log["closed_sessions"] == 2


def test_copilot_suggest_timeout_raises_ai_error():
    ai, _ = make_client(timeout=0.05, delay=5, content="{}")
    with pytest.raises(AIError):
        ai.suggest_steps(make_context(), "first")


def test_prompt_files_exist():
    from first_step.ai.copilot import load_prompt

    assert "2-4" in load_prompt("steps_first.md")
    assert "exactly one" in load_prompt("steps_smaller.md")


def test_prompts_demand_integer_minutes_and_show_example():
    from first_step.ai.copilot import load_prompt

    example = '{"steps": [{"text": "Find the shop\'s phone number", "estimated_minutes": 2, "communication_type": "none"}'
    for name in ("steps_first.md", "steps_smaller.md"):
        text = load_prompt(name)
        assert "estimated_minutes" in text and example in text
        assert "between 1 and 5" in text and "no markdown" in text


def copilot_client_for(minutes_json):
    item = '{"text": "Zorblax the quux", "communication_type": "none"%s}' % minutes_json
    return json_reply('{"steps": [%s, {"text": "Second", "estimated_minutes": 3, "communication_type": "none"}]}' % item)[0]


MINUTES_CASES = {
    "missing key": ("", "FirstMinutesMissing"),
    "null": (', "estimated_minutes": null', "FirstMinutesMissing"),
    "abc": (', "estimated_minutes": "abc"', "FirstMinutesNotInteger"),
    "float": (', "estimated_minutes": 1.5', "FirstMinutesNotInteger"),
    "eight": (', "estimated_minutes": 8', "FirstMinutesOver5"),
}


@pytest.mark.parametrize("name", MINUTES_CASES)
def test_first_minutes_reason_codes(client, name):
    frag, reason = MINUTES_CASES[name]
    ai = copilot_client_for(frag)
    app.dependency_overrides[get_ai_client] = lambda: ai
    try:
        tid = task(client)
        r = client.post(f"/api/tasks/{tid}/ai/first-step")
        assert r.status_code == 502
        assert client.get(f"/api/tasks/{tid}").json()["steps"] == []
        assert msgs(client, tid) == []
        with pytest.raises(AIError, match=f"InvalidSuggestions:{reason}$"):
            from first_step.ai import validate_suggestions

            validate_suggestions("first", ai.suggest_steps(make_context(), "first"))
    finally:
        app.dependency_overrides.clear()


def test_string_minutes_integer_is_accepted_and_saved(client):
    ai = copilot_client_for(', "estimated_minutes": "3"')
    app.dependency_overrides[get_ai_client] = lambda: ai
    try:
        tid = task(client)
        r = client.post(f"/api/tasks/{tid}/ai/first-step")
        assert r.status_code == 200
        assert r.json()["steps"][0]["estimated_minutes"] == 3
    finally:
        app.dependency_overrides.clear()


def test_failure_warning_has_details_but_no_step_text(client, caplog):
    ai = copilot_client_for(', "estimated_minutes": 8, "extra": 1')
    app.dependency_overrides[get_ai_client] = lambda: ai
    try:
        tid = task(client)
        with caplog.at_level("INFO"):
            client.post(f"/api/tasks/{tid}/ai/first-step")
    finally:
        app.dependency_overrides.clear()
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1
    w = warnings[0]
    assert "FirstMinutesOver5" in w and "first_minutes=8" in w and "count=2" in w
    assert "['communication_type', 'estimated_minutes', 'extra', 'text']" in w
    assert "['communication_type', 'estimated_minutes', 'text']" in w
    assert "Zorblax" not in caplog.text and "Second" not in caplog.text


def test_openapi_has_ai_paths(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/tasks/{task_id}/ai/first-step" in paths
    assert "/api/tasks/{task_id}/ai/smaller" in paths


def test_copilot_suggest_works_with_empty_history():
    ai, log = json_reply('{"steps": [{"text": "a", "estimated_minutes": 1, "communication_type": "none"}]}')
    ctx = make_context()
    ctx = type(ctx)(about_me=ctx.about_me, task=ctx.task, history=[])
    assert ai.suggest_steps(ctx, "first") == [StepSuggestion("a", 1, "none")]
    assert "Return the JSON now." in log["prompts"][0]


# ---- communication_type ----

def steps_of(client, tid):
    return client.get(f"/api/tasks/{tid}").json()["steps"]


def test_fake_client_classifies_deterministically(client, fake):
    tid = task(client)
    r = client.post(f"/api/tasks/{tid}/ai/first-step")
    assert [s["communication_type"] for s in r.json()["steps"]] == ["none", "phone_call", "in_person"]


def test_ai_persists_communication_type(client):
    use([S("Find number", 2), StepSuggestion("Call the shop", 5, "phone_call")])
    tid = task(client)
    r = client.post(f"/api/tasks/{tid}/ai/first-step")
    assert [s["communication_type"] for s in r.json()["steps"]] == ["none", "phone_call"]


@pytest.mark.parametrize("bad", [None, "", "video_call", "PHONE_CALL", 3])
def test_invalid_classification_returns_502_and_saves_nothing(client, bad):
    use([S("Find number", 2), StepSuggestion("Call the shop", 5, bad)])
    tid = task(client)
    r = client.post(f"/api/tasks/{tid}/ai/first-step")
    assert r.status_code == 502
    assert steps_of(client, tid) == [] and msgs(client, tid) == []


def test_smaller_invalid_classification_saves_nothing(client):
    tid = task(client)
    client.post(f"/api/tasks/{tid}/steps", json={"text": "Phone them", "communication_type": "phone_call"})
    use([StepSuggestion("Find number", 2, "email")])
    assert client.post(f"/api/tasks/{tid}/ai/smaller").status_code == 502
    assert len(steps_of(client, tid)) == 1 and msgs(client, tid) == []


def test_smaller_keeps_existing_communication_types(client):
    tid = task(client)
    client.post(f"/api/tasks/{tid}/steps", json={"text": "Phone them", "communication_type": "phone_call"})
    client.post(f"/api/tasks/{tid}/steps", json={"text": "Visit", "communication_type": "in_person"})
    use([StepSuggestion("Find number", 2, "none")])
    r = client.post(f"/api/tasks/{tid}/ai/smaller")
    assert [s["communication_type"] for s in r.json()["steps"]] == ["none", "phone_call", "in_person"]


def test_copilot_missing_communication_type_is_error():
    ai, _ = json_reply('{"steps": [{"text": "a", "estimated_minutes": 1}, {"text": "b", "estimated_minutes": 1}]}')
    got = ai.suggest_steps(make_context(), "first")
    from first_step.ai.validation import validate_suggestions

    with pytest.raises(AIError):
        validate_suggestions("first", got)


def test_prompts_describe_communication_type():
    from first_step.ai.copilot import load_prompt

    for name in ("steps_first.md", "steps_smaller.md"):
        text = load_prompt(name)
        assert '"communication_type"' in text and "phone_call" in text and "in_person" in text

import asyncio
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from first_step.ai import AIError, get_ai_client
from first_step.ai.base import ChatContext, ChatMessage, StepInfo, TaskSnapshot
from first_step.ai.copilot import CopilotAIClient, build_prompt, load_system_prompt
from first_step.ai.fake import FakeAIClient


def make_context(about="Likes short answers.", title="Renew library card", last="Where do I start?"):
    task = TaskSnapshot(
        title=title,
        kind="general",
        status="ready",
        estimated_minutes=10,
        due_on="2031-01-02",
        follow_up_on=None,
        notes="Bring a form.",
        steps=[StepInfo("Find the form", True), StepInfo("Fill the form", False)],
        next_step="Fill the form",
    )
    history = [
        ChatMessage("user", "hello"),
        ChatMessage("assistant", "hi there"),
        ChatMessage("user", last),
    ]
    return ChatContext(about_me=about, task=task, history=history)


class FakeSession:
    def __init__(self, log, content="Try the form.", fail=None, delay=0):
        self.log, self.content, self.fail, self.delay = log, content, fail, delay

    async def send_and_wait(self, prompt, timeout):
        self.log["prompts"].append(prompt)
        self.log["timeout"] = timeout
        if self.fail:
            raise self.fail
        if self.delay:
            await asyncio.sleep(self.delay)
        return SimpleNamespace(data=SimpleNamespace(content=self.content))

    async def disconnect(self):
        self.log["closed_sessions"] += 1


class FakeSDKClient:
    def __init__(self, log, **session_kwargs):
        self.log, self.session_kwargs = log, session_kwargs

    async def start(self):
        self.log["clients_started"] += 1

    async def create_session(self, **config):
        self.log["configs"].append(config)
        return FakeSession(self.log, **self.session_kwargs)

    async def stop(self):
        self.log["clients_stopped"] += 1


def make_client(model=None, timeout=90.0, **session_kwargs):
    log = {"prompts": [], "configs": [], "closed_sessions": 0, "clients_started": 0, "clients_stopped": 0}
    ai = CopilotAIClient(
        model=model, timeout=timeout, client_factory=lambda wd: FakeSDKClient(log, **session_kwargs)
    )
    return ai, log


def test_prompt_order_and_system_prompt():
    ai, log = make_client()
    assert ai.reply(make_context()) == "Try the form."
    prompt = log["prompts"][0]
    order = [
        "Likes short answers.",
        "Title: Renew library card",
        "[x] Find the form",
        "[ ] Fill the form",
        "Next step: Fill the form",
        "user: hello",
        "assistant: hi there",
        "Where do I start?",
    ]
    positions = [prompt.index(s) for s in order]
    assert positions == sorted(positions)
    config = log["configs"][0]
    assert config["system_message"]["content"] == load_system_prompt()
    assert config["available_tools"] == []
    assert log["timeout"] == 90.0


def test_model_env_and_default(monkeypatch):
    monkeypatch.setenv("FIRST_STEP_AI_PROVIDER", "copilot")
    monkeypatch.setenv("FIRST_STEP_AI_MODEL", "model-x")
    assert get_ai_client().model == "model-x"
    monkeypatch.delenv("FIRST_STEP_AI_MODEL")
    assert get_ai_client().model is None
    ai, log = make_client(model="model-x")
    ai.reply(make_context())
    assert log["configs"][0]["model"] == "model-x"
    ai, log = make_client()
    ai.reply(make_context())
    assert "model" not in log["configs"][0]


def test_errors_raise_ai_error():
    ai, _ = make_client(fail=RuntimeError("secret details"))
    with pytest.raises(AIError) as e:
        ai.reply(make_context())
    assert "secret" not in str(e.value)
    ai, _ = make_client(content="   ")
    with pytest.raises(AIError):
        ai.reply(make_context())
    ai, _ = make_client(timeout=0.05, delay=5)
    with pytest.raises(AIError):
        ai.reply(make_context())


def test_fresh_session_per_call_and_no_leak():
    ai, log = make_client()
    ai.reply(make_context(about="Secret-free alpha", title="Task Alpha"))
    ai.reply(make_context(about="Other beta", title="Task Beta"))
    assert log["clients_started"] == log["clients_stopped"] == 2
    assert log["closed_sessions"] == 2
    assert "Alpha" not in log["prompts"][1] and "alpha" not in log["prompts"][1]
    assert "Task Beta" in log["prompts"][1]


def test_session_closed_after_failure():
    ai, log = make_client(fail=RuntimeError("x"))
    with pytest.raises(AIError):
        ai.reply(make_context())
    assert log["closed_sessions"] == 1 and log["clients_stopped"] == 1


def test_get_ai_client_selection(monkeypatch):
    monkeypatch.delenv("FIRST_STEP_AI_PROVIDER", raising=False)
    assert isinstance(get_ai_client(), FakeAIClient)
    monkeypatch.setenv("FIRST_STEP_AI_PROVIDER", "copilot")
    assert isinstance(get_ai_client(), CopilotAIClient)
    monkeypatch.setenv("FIRST_STEP_AI_PROVIDER", "nope")
    with pytest.raises(AIError, match="FIRST_STEP_AI_PROVIDER"):
        get_ai_client()


def test_system_prompt_file_loaded():
    assert Path(__file__).parents[1].joinpath("first_step/ai/prompts/chat_system.md").exists()
    assert "one life task" in load_system_prompt()
    assert "Next step" in build_prompt(make_context())


def test_only_ai_package_imports_vendor_sdk():
    root = Path(__file__).parents[1] / "first_step"
    pattern = re.compile(r"^\s*(import|from)\s+copilot\b", re.M)
    offenders = [
        str(p.relative_to(root))
        for p in root.rglob("*.py")
        if "ai" not in p.relative_to(root).parts[:1] and pattern.search(p.read_text())
    ]
    assert offenders == []

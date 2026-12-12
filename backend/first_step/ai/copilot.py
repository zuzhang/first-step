import asyncio
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, List, Optional

from .base import AIError, ChatContext, PrepTarget, StepSuggestion

PROVIDER = "copilot"
TIMEOUT_SECONDS = 90.0
PROMPT_PATH = Path(__file__).parent / "prompts" / "chat_system.md"

logger = logging.getLogger("first_step.ai")


def load_prompt(name: str) -> str:
    return (PROMPT_PATH.parent / name).read_text(encoding="utf-8").strip()


def load_system_prompt() -> str:
    return load_prompt("chat_system.md")


STEPS_PROMPTS = {"first": "steps_first.md", "smaller": "steps_smaller.md"}


def _minutes_value(value: Any) -> Any:
    """Accept an integer-valued string like "3"; anything else is passed on for validation."""
    if isinstance(value, str) and value.strip().isdecimal() and value.strip().isascii():
        return int(value.strip())
    return value


def _strip_fences(text: str) -> str:
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[1] if "\n" in body else ""
        body = body.rsplit("```", 1)[0]
    return body


def parse_prep_pack(text: str) -> dict:
    try:
        data = json.loads(_strip_fences(text))
    except ValueError:
        raise AIError("InvalidJson") from None
    if not isinstance(data, dict):
        raise AIError("InvalidJson")
    return data


def parse_suggestions(text: str) -> List[StepSuggestion]:
    """Parse the model's JSON answer. Validation of the content happens elsewhere."""
    try:
        data = json.loads(_strip_fences(text))
        return [
            StepSuggestion(
                text=item["text"],
                estimated_minutes=_minutes_value(item.get("estimated_minutes")),
                communication_type=item.get("communication_type"),
                keys=tuple(item.keys()),
            )
            for item in data["steps"]
        ]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise AIError("InvalidJson") from None


def build_prompt(context: ChatContext, closing: str = "Reply to the new message.",
    last_is_new_message: bool = True,
    target: Optional[PrepTarget] = None,
) -> str:
    """Everything the model needs for one call, built fresh from the context."""
    task = context.task
    lines = ["## About me", context.about_me.strip() or "(empty)", "", "## Task"]
    lines += [f"Title: {task.title}", f"Kind: {task.kind}", f"Status: {task.status}"]
    for label, value in (
        ("Estimated minutes", task.estimated_minutes),
        ("Due on", task.due_on),
        ("Follow up on", task.follow_up_on),
        ("Notes", task.notes),
    ):
        if value not in (None, ""):
            lines.append(f"{label}: {value}")
    lines.append("Steps:")
    if task.steps:
        lines += [f"{i}. [{'x' if s.done else ' '}] {s.text}" for i, s in enumerate(task.steps, 1)]
    else:
        lines.append("(none yet)")
    lines.append(f"Next step: {task.next_step or '(none)'}")
    if target is not None:
        lines += [
            "",
            "## Conversation to prepare",
            f"Step: {target.step_text}",
            f"Communication type: {target.communication_type}",
        ]
    lines += ["", "## Conversation so far (oldest first)"]
    if last_is_new_message:
        past, new = context.history[:-1], context.history[-1].content
    else:
        past, new = context.history, None
    lines += [f"{m.role}: {m.content}" for m in past] or ["(none)"]
    if new is not None:
        lines += ["", "## New message from the user", new]
    lines += ["", closing]
    return "\n".join(lines)


def _default_client_factory(workdir: str) -> Any:
    from copilot import CopilotClient

    return CopilotClient(working_directory=workdir, log_level="error")


def _deny_all(request: Any, invocation: Any) -> Any:
    from copilot.generated.rpc import PermissionDecisionReject

    return PermissionDecisionReject(feedback="Tools are not available in this chat.")


class CopilotAIClient:
    """GitHub Copilot SDK provider. Uses the logged-in Copilot CLI; stores no credentials.

    Stateless: each reply starts a fresh client and session, closes both afterwards.
    """

    def __init__(
        self,
        model: Optional[str] = None,
        timeout: float = TIMEOUT_SECONDS,
        client_factory: Callable[[str], Any] = _default_client_factory,
    ) -> None:
        self.model = model or None
        self.timeout = timeout
        self._client_factory = client_factory

    def reply(self, context: ChatContext) -> str:
        return self._call("reply", load_system_prompt(), build_prompt(context))

    def suggest_steps(self, context: ChatContext, mode: str) -> List[StepSuggestion]:
        if mode not in STEPS_PROMPTS:
            raise AIError("InvalidMode")
        prompt = build_prompt(context, closing="Return the JSON now.", last_is_new_message=False)
        text = self._call(f"steps_{mode}", load_prompt(STEPS_PROMPTS[mode]), prompt)
        return parse_suggestions(text)

    def prep_pack(self, context: ChatContext, target: PrepTarget) -> dict:
        prompt = build_prompt(
            context, closing="Return the JSON now.", last_is_new_message=False, target=target
        )
        return parse_prep_pack(self._call("prep_pack", load_prompt("prep_pack.md"), prompt))

    def _call(self, operation: str, system_prompt: str, prompt: str) -> str:
        started = time.monotonic()
        outcome = "ok"
        try:
            return asyncio.run(
                asyncio.wait_for(self._run(system_prompt, prompt), self.timeout + 10)
            )
        except BaseException as e:
            outcome = type(e).__name__
            if isinstance(e, AIError):
                raise
            raise AIError(outcome) from None
        finally:
            logger.info(
                "ai provider=%s op=%s duration=%.2fs outcome=%s",
                PROVIDER,
                operation,
                time.monotonic() - started,
                outcome,
            )

    async def _run(self, system_prompt: str, prompt: str) -> str:
        with tempfile.TemporaryDirectory(prefix="first-step-ai-") as workdir:
            client = self._client_factory(workdir)
            await client.start()
            session = None
            try:
                config: dict = {
                    "on_permission_request": _deny_all,
                    "system_message": {"mode": "append", "content": system_prompt},
                    "available_tools": [],
                    "working_directory": workdir,
                }
                if self.model:
                    config["model"] = self.model
                session = await client.create_session(**config)
                result = await asyncio.wait_for(
                    session.send_and_wait(prompt, timeout=self.timeout), self.timeout
                )
                text = ((result.data.content if result else "") or "").strip()
            finally:
                try:
                    if session is not None:
                        await session.disconnect()
                finally:
                    await client.stop()
        if not text:
            raise AIError("EmptyReply")
        return text


def from_env() -> CopilotAIClient:
    return CopilotAIClient(model=os.environ.get("FIRST_STEP_AI_MODEL"))

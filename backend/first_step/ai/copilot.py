import asyncio
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Optional

from .base import AIError, ChatContext

PROVIDER = "copilot"
TIMEOUT_SECONDS = 90.0
PROMPT_PATH = Path(__file__).parent / "prompts" / "chat_system.md"

logger = logging.getLogger("first_step.ai")


def load_system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def build_prompt(context: ChatContext) -> str:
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
    lines += ["", "## Conversation so far (oldest first)"]
    lines += [f"{m.role}: {m.content}" for m in context.history[:-1]] or ["(none)"]
    lines += ["", "## New message from the user", context.history[-1].content]
    lines += ["", "Reply to the new message."]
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
        started = time.monotonic()
        outcome = "ok"
        try:
            text = asyncio.run(asyncio.wait_for(self._reply(context), self.timeout + 10))
        except BaseException as e:
            outcome = type(e).__name__
            if isinstance(e, AIError):
                raise
            raise AIError(outcome) from None
        finally:
            logger.info(
                "ai provider=%s duration=%.2fs outcome=%s",
                PROVIDER,
                time.monotonic() - started,
                outcome,
            )
        return text

    async def _reply(self, context: ChatContext) -> str:
        with tempfile.TemporaryDirectory(prefix="first-step-ai-") as workdir:
            client = self._client_factory(workdir)
            await client.start()
            session = None
            try:
                config: dict = {
                    "on_permission_request": _deny_all,
                    "system_message": {"mode": "append", "content": load_system_prompt()},
                    "available_tools": [],
                    "working_directory": workdir,
                }
                if self.model:
                    config["model"] = self.model
                session = await client.create_session(**config)
                result = await asyncio.wait_for(
                    session.send_and_wait(build_prompt(context), timeout=self.timeout),
                    self.timeout,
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

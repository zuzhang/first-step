from typing import List, Optional

from typing_extensions import Literal

from .base import ChatContext, StepSuggestion


class FakeAIClient:
    """Deterministic, offline client. Its reply shows which context it received."""

    def __init__(self, suggestions: Optional[list] = None) -> None:
        # Tests can pass `suggestions` to force (possibly invalid) output.
        self._suggestions = suggestions
        self.contexts: List[ChatContext] = []

    def reply(self, context: ChatContext) -> str:
        last = context.history[-1].content if context.history else ""
        return (
            f"[fake] task={context.task.title}; history={len(context.history)}; "
            f"about_me={'yes' if context.about_me else 'no'}; you said: {last}"
        )

    def suggest_steps(
        self, context: ChatContext, mode: Literal["first", "smaller"]
    ) -> List[StepSuggestion]:
        self.contexts.append(context)
        if self._suggestions is not None:
            return self._suggestions
        if mode == "smaller":
            return [StepSuggestion(f"[fake] Smaller: {context.task.next_step or ''}"[:200], 1)]
        title = context.task.title
        return [
            StepSuggestion(f"[fake] Step 1 for {title}", 2),
            StepSuggestion(f"[fake] Step 2 for {title}", 10),
            StepSuggestion(f"[fake] Step 3 for {title}", None),
        ]

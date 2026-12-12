from typing import Any, List, Optional

from typing_extensions import Literal

from .base import ChatContext, StepSuggestion


class FakeAIClient:
    """Deterministic, offline client. Its reply shows which context it received."""

    def __init__(self, suggestions: Optional[list] = None, pack: Any = None) -> None:
        # Tests can pass `suggestions` to force (possibly invalid) output.
        self._suggestions = suggestions
        self._pack = pack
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
            return [StepSuggestion(f"[fake] Smaller: {context.task.next_step or ''}"[:200], 1, "none")]
        title = context.task.title
        return [
            StepSuggestion(f"[fake] Step 1 for {title}", 2, "none"),
            StepSuggestion(f"[fake] Step 2 for {title}", 10, "phone_call"),
            StepSuggestion(f"[fake] Step 3 for {title}", None, "in_person"),
        ]

    def prep_pack(self, context: ChatContext) -> dict:
        self.contexts.append(context)
        if self._pack is not None:
            return self._pack
        return {
            "have_ready": ["Your account number", "A pen and paper"],
            "opening_line": f"Hello, I am calling about {context.task.title}.",
            "qa": [
                {"they_ask": "Can I have your name?", "you_say": "My name is [your name]."},
                {"they_ask": "What is the date of birth?", "you_say": "It is [date of birth]."},
            ],
            "backup_phrases": ["Could you repeat that, please?", "Can you spell that for me?"],
            "no_call_option": None,
            "glossary": [
                {"term": "repeat", "note_en": "say it again", "note_zh": "重复"},
                {"term": "voucher", "note_en": "a paper for a discount", "note_zh": "优惠券"},
            ],
        }

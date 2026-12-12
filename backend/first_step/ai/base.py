from dataclasses import dataclass, field
from typing import List, Optional

from typing_extensions import Literal, Protocol


class AIError(Exception):
    """Raised by any provider when it cannot produce a reply."""


class AIConfigError(AIError):
    """Raised when the AI provider is misconfigured."""


@dataclass(frozen=True)
class StepInfo:
    text: str
    done: bool


@dataclass(frozen=True)
class TaskSnapshot:
    title: str
    kind: str
    status: str
    estimated_minutes: Optional[int]
    due_on: Optional[str]
    follow_up_on: Optional[str]
    notes: Optional[str]
    steps: List[StepInfo]
    next_step: Optional[str]


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class ChatContext:
    about_me: str
    task: TaskSnapshot
    # Oldest first; the last item is the new user message.
    history: List[ChatMessage]


@dataclass(frozen=True)
class StepSuggestion:
    text: str
    estimated_minutes: Optional[int]
    # "none", "phone_call" or "in_person"; None means the provider omitted it (invalid).
    communication_type: Optional[str] = None
    # Keys the provider received for this item; used only for diagnostics.
    keys: tuple = field(default=(), compare=False)


@dataclass(frozen=True)
class PrepTarget:
    """The step to prepare for and how the person will talk to someone."""

    step_text: str
    communication_type: str  # "phone_call" or "in_person"


class AIClient(Protocol):
    def reply(self, context: ChatContext) -> str: ...

    def suggest_steps(
        self, context: ChatContext, mode: Literal["first", "smaller"]
    ) -> List[StepSuggestion]: ...

    def prep_pack(self, context: ChatContext, target: PrepTarget) -> dict: ...

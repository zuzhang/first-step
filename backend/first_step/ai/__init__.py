import os

from .base import AIClient, AIConfigError, AIError, ChatContext, ChatMessage, PrepTarget, StepInfo, StepSuggestion, TaskSnapshot
from .validation import validate_prep_pack, validate_suggestions
from .fake import FakeAIClient

__all__ = [
    "AIClient",
    "AIConfigError",
    "AIError",
    "ChatContext",
    "ChatMessage",
    "PrepTarget",
    "StepInfo",
    "StepSuggestion",
    "TaskSnapshot",
    "validate_prep_pack",
    "validate_suggestions",
    "get_ai_client",
]


def get_ai_client() -> AIClient:
    """Pick the provider from FIRST_STEP_AI_PROVIDER. Also a FastAPI dependency."""
    provider = os.environ.get("FIRST_STEP_AI_PROVIDER", "fake")
    if provider == "fake":
        return FakeAIClient()
    if provider == "copilot":
        from .copilot import from_env

        return from_env()
    raise AIConfigError(
        f"Unsupported FIRST_STEP_AI_PROVIDER {provider!r}. Supported: 'fake', 'copilot'."
    )

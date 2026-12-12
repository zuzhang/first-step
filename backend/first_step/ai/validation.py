import logging
from typing import Any, List, Optional

from .base import AIError, StepSuggestion

MAX_TEXT = 200
MAX_MINUTES = 480
TINY_MINUTES = 5

logger = logging.getLogger("first_step")


def _received(value: Any) -> str:
    """Describe a minutes value for logs: numbers and short strings only, never step text."""
    if value is None:
        return "null"
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        return repr(value)[:20]
    return type(value).__name__


def _fail(reason: str, suggestions: Any) -> AIError:
    items = suggestions if isinstance(suggestions, (list, tuple)) else []
    first = getattr(items[0], "estimated_minutes", None) if items else None
    keys = [sorted(getattr(s, "keys", ())) for s in items]
    logger.warning(
        "AI suggestion invalid: reason=%s count=%d first_minutes=%s keys=%s",
        reason,
        len(items),
        _received(first),
        keys,
    )
    return AIError(f"InvalidSuggestions:{reason}")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_suggestions(
    mode: str, suggestions: Any, next_step: Optional[str] = None
) -> List[StepSuggestion]:
    """Provider-neutral check of AI step suggestions. Returns cleaned copies or raises AIError."""
    if not isinstance(suggestions, (list, tuple)):
        raise _fail("NotList", suggestions)
    if mode == "first":
        if not 2 <= len(suggestions) <= 4:
            raise _fail("BadCount", suggestions)
    elif mode == "smaller":
        if len(suggestions) != 1:
            raise _fail("BadCount", suggestions)
    else:
        raise AIError("InvalidMode")

    first_minutes = getattr(suggestions[0], "estimated_minutes", None)
    if first_minutes is None:
        raise _fail("FirstMinutesMissing", suggestions)
    if not _is_int(first_minutes):
        raise _fail("FirstMinutesNotInteger", suggestions)
    if first_minutes > TINY_MINUTES:
        raise _fail("FirstMinutesOver5", suggestions)

    cleaned = []
    for s in suggestions:
        text, minutes = getattr(s, "text", None), getattr(s, "estimated_minutes", None)
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= MAX_TEXT:
            raise _fail("BadText", suggestions)
        if minutes is not None and (not _is_int(minutes) or not 1 <= minutes <= MAX_MINUTES):
            raise _fail("BadMinutes", suggestions)
        cleaned.append(StepSuggestion(text=text.strip(), estimated_minutes=minutes))

    if mode == "smaller" and next_step is not None and cleaned[0].text.lower() == next_step.strip().lower():
        raise _fail("SameAsCurrent", suggestions)
    return cleaned

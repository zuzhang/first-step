import logging
from typing import Any, List, Optional

from ..schemas import PrepGlossaryItem, PrepPack, PrepQa
from .base import AIError, StepSuggestion

MAX_TEXT = 200
MAX_MINUTES = 480
TINY_MINUTES = 5
COMMUNICATION_TYPES = ("none", "phone_call", "in_person")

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
        comm = getattr(s, "communication_type", None)
        if not isinstance(comm, str) or comm not in COMMUNICATION_TYPES:
            raise _fail("BadCommunicationType", suggestions)
        cleaned.append(
            StepSuggestion(text=text.strip(), estimated_minutes=minutes, communication_type=comm)
        )

    if mode == "smaller" and next_step is not None and cleaned[0].text.lower() == next_step.strip().lower():
        raise _fail("SameAsCurrent", suggestions)
    return cleaned


class _PrepFail(Exception):
    pass


def _prep_text(value: Any, maximum: int, code: str, minimum: int = 1) -> str:
    if not isinstance(value, str) or len(value.strip()) < minimum:
        raise _PrepFail(f"{code}Missing")
    if len(value.strip()) > maximum:
        raise _PrepFail(f"{code}TooLong")
    return value.strip()


def _prep_list(raw: dict, key: str, low: int, high: int, code: str) -> list:
    value = raw.get(key, [] if low == 0 else None)
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise _PrepFail(f"{code}Count")
    return value


def _prep_object(item: Any, code: str) -> dict:
    if not isinstance(item, dict):
        raise _PrepFail(f"{code}Missing")
    return item


def _build_prep_pack(raw: Any) -> PrepPack:
    if not isinstance(raw, dict):
        raise _PrepFail("PrepNotObject")
    have_ready = [_prep_text(x, 80, "PrepHaveReady") for x in _prep_list(raw, "have_ready", 0, 6, "PrepHaveReady")]
    opening = _prep_text(raw.get("opening_line"), 300, "PrepOpening")
    qa = []
    for item in _prep_list(raw, "qa", 2, 8, "PrepQa"):
        item = _prep_object(item, "PrepQaTheyAsk")
        qa.append(
            PrepQa(
                they_ask=_prep_text(item.get("they_ask"), 300, "PrepQaTheyAsk"),
                you_say=_prep_text(item.get("you_say"), 300, "PrepQaYouSay"),
            )
        )
    backup = [_prep_text(x, 200, "PrepBackup") for x in _prep_list(raw, "backup_phrases", 2, 5, "PrepBackup")]
    no_call = raw.get("no_call_option")
    if no_call is not None:
        no_call = _prep_text(no_call, 300, "PrepNoCallOption")
    glossary = []
    for item in _prep_list(raw, "glossary", 0, 6, "PrepGlossary"):
        item = _prep_object(item, "PrepGlossaryTerm")
        glossary.append(
            PrepGlossaryItem(
                term=_prep_text(item.get("term"), 40, "PrepGlossaryTerm"),
                note_en=_prep_text(item.get("note_en"), 120, "PrepGlossaryNoteEn"),
                note_zh=_prep_text(item.get("note_zh"), 40, "PrepGlossaryNoteZh"),
            )
        )
    text = "\n".join(
        [opening, *have_ready, *backup, *[f"{q.they_ask}\n{q.you_say}" for q in qa]]
    ).lower()
    kept, seen = [], set()
    for g in glossary:
        key = g.term.lower()
        if key in seen or key not in text:
            continue
        seen.add(key)
        kept.append(g)
    return PrepPack(
        have_ready=have_ready,
        opening_line=opening,
        qa=qa,
        backup_phrases=backup,
        no_call_option=no_call,
        glossary=kept,
    )


def validate_prep_pack(raw: Any) -> PrepPack:
    """Provider-neutral check of a raw prep pack. Drops unused glossary terms; raises AIError otherwise."""
    try:
        return _build_prep_pack(raw)
    except _PrepFail as e:
        keys = sorted(raw.keys()) if isinstance(raw, dict) else []
        logger.warning("AI prep pack invalid: reason=%s keys=%s", e, keys)
        raise AIError(str(e)) from None

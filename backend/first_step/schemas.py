import re
from datetime import date
from typing import List, Optional

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator
from typing_extensions import Annotated, Literal

TaskKind = Literal["general", "call"]
CommunicationType = Literal["none", "phone_call", "in_person"]
TaskStatus = Literal["not_started", "ready", "in_progress", "waiting", "done"]


def _check_date(value: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("must be YYYY-MM-DD")
    date.fromisoformat(value)
    return value


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
StepText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Notes = Annotated[str, StringConstraints(max_length=2000)]
Minutes = Annotated[int, Field(strict=True, ge=1, le=480)]
DateStr = Annotated[str, AfterValidator(_check_date)]


def _reject_null(model: BaseModel, names) -> None:
    for name in names:
        if name in model.model_fields_set and getattr(model, name) is None:
            raise ValueError(f"{name} cannot be null")


class TaskCreate(BaseModel):
    title: Title
    kind: TaskKind = "general"
    estimated_minutes: Optional[Minutes] = None
    due_on: Optional[DateStr] = None
    notes: Optional[Notes] = None


class TaskPatch(BaseModel):
    title: Optional[Title] = None
    kind: Optional[TaskKind] = None
    status: Optional[TaskStatus] = None
    estimated_minutes: Optional[Minutes] = None
    due_on: Optional[DateStr] = None
    follow_up_on: Optional[DateStr] = None
    notes: Optional[Notes] = None

    @model_validator(mode="after")
    def _no_null_required(self):
        _reject_null(self, ("title", "kind", "status"))
        return self


class StepCreate(BaseModel):
    text: StepText
    estimated_minutes: Optional[Minutes] = None
    position: Optional[Annotated[int, Field(strict=True, ge=0)]] = None
    communication_type: CommunicationType = "none"


class StepPatch(BaseModel):
    text: Optional[StepText] = None
    estimated_minutes: Optional[Minutes] = None
    communication_type: Optional[CommunicationType] = None

    @model_validator(mode="after")
    def _no_null_required(self):
        _reject_null(self, ("text", "communication_type"))
        return self


class StepOut(BaseModel):
    id: int
    position: int
    text: str
    estimated_minutes: Optional[int]
    done: bool
    done_at: Optional[str]
    communication_type: CommunicationType


class TaskOut(BaseModel):
    id: int
    title: str
    kind: TaskKind
    status: TaskStatus
    estimated_minutes: Optional[int]
    due_on: Optional[str]
    follow_up_on: Optional[str]
    notes: Optional[str]
    created_at: str
    updated_at: str
    completed_at: Optional[str]
    steps: List[StepOut]
    next_step: Optional[StepOut]


class PrepQa(BaseModel):
    they_ask: str
    you_say: str


class PrepGlossaryItem(BaseModel):
    term: str
    note_en: str
    note_zh: str


class PrepPack(BaseModel):
    have_ready: List[str]
    opening_line: str
    qa: List[PrepQa]
    backup_phrases: List[str]
    no_call_option: Optional[str]
    glossary: List[PrepGlossaryItem]


class PrepPackIn(BaseModel):
    feedback: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]] = None
    regenerate: bool = False


class PrepPackOut(PrepPack):
    communication_type: Literal["phone_call", "in_person"]
    created_at: str
    updated_at: str

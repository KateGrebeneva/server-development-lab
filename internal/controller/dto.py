from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from internal.domain import Subject, Task


# Раньше в шаблонах стояло "\\s" в raw-строке: это буква «s» и обратный слэш, а не пробел,
# поэтому адрес вроде student@example.com не проходил проверку.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SubjectCreateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=255)
    color: str = Field(default="#7012CE", pattern=r"^#[0-9A-Fa-f]{6}$")
    category: str | None = Field(default=None, max_length=50)
    time_studied_minutes: int = Field(default=0, ge=0)

class SubjectUpdateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=255)
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    category: str | None = Field(default=None, max_length=50)
    time_studied_minutes: int = Field(default=0, ge=0)

class SubjectResponse(BaseModel):
    id: int
    user_id: int
    name: str
    color: str
    category: str | None
    time_studied_minutes: int
    created_at: datetime | None
    updated_at: datetime | None
    @classmethod
    def from_domain(cls, item: Subject) -> "SubjectResponse":
        return cls(**item.model_dump())

class TaskCreateRequest(StrictRequest):
    subject_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=500)
    description: str | None = None
    priority: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    due_date: datetime | None = None

class TaskPatchRequest(StrictRequest):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    priority: str | None = Field(default=None, pattern=r"^(low|medium|high)$")
    is_completed: bool | None = None
    due_date: datetime | None = None

class TaskResponse(BaseModel):
    id: int
    subject_id: int
    title: str
    description: str | None
    priority: str
    is_completed: bool
    due_date: datetime | None
    created_at: datetime | None
    updated_at: datetime | None
    @classmethod
    def from_domain(cls, item: Task) -> "TaskResponse":
        return cls(**item.model_dump())

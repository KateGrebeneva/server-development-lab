from datetime import date, datetime, time
from pydantic import ConfigDict, Field, model_validator
from internal.controller.dto import EMAIL_PATTERN, StrictRequest

class UserCreateRequest(StrictRequest):
    # Пароль нельзя обрезать по краям: он хэшируется ровно в том виде, в котором введён.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    email: str = Field(min_length=3, max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=255)
    name: str = Field(min_length=1, max_length=255)
    role: str = Field(default="student", pattern=r"^(student|parent|teacher|admin)$")
    avatar_url: str | None = Field(default=None, max_length=500)
    theme: str = Field(default="light", pattern=r"^(light|dark|system)$")

class UserUpdateRequest(StrictRequest):
    email: str = Field(min_length=3, max_length=255, pattern=EMAIL_PATTERN)
    name: str = Field(min_length=1, max_length=255)
    role: str = Field(pattern=r"^(student|parent|teacher|admin)$")
    avatar_url: str | None = Field(default=None, max_length=500)
    theme: str = Field(pattern=r"^(light|dark|system)$")

class SubjectCreateDTO(StrictRequest):
    user_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=255)
    color: str = Field(default="#7012CE", pattern=r"^#[0-9A-Fa-f]{6}$")
    category: str | None = Field(default=None, max_length=50)
    time_studied_minutes: int = Field(default=0, ge=0)
class SubjectUpdateDTO(SubjectCreateDTO): pass

class TaskCreateDTO(StrictRequest):
    subject_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=500)
    description: str | None = None
    priority: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    is_completed: bool = False
    due_date: datetime | None = None
class TaskUpdateDTO(TaskCreateDTO): pass

class GoalCreateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=500)
    type: str = Field(pattern=r"^(daily|weekly|monthly)$")
    target_value: int = Field(gt=0)
    current_value: int = Field(default=0, ge=0)
    color: str | None = Field(default="#7012CE", pattern=r"^#[0-9A-Fa-f]{6}$")
    is_completed: bool = False
    period_start: date
    period_end: date
    @model_validator(mode="after")
    def valid_period(self):
        if self.period_end < self.period_start:
            raise ValueError("period_end must be on or after period_start")
        return self
class GoalUpdateRequest(GoalCreateRequest): pass

class AchievementCreateRequest(StrictRequest):
    code: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    icon_name: str | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
class AchievementUpdateRequest(AchievementCreateRequest): pass

class StudySessionCreateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    subject_id: int | None = Field(default=None, gt=0)
    goal: str = Field(min_length=1, max_length=500)
    work_interval: int = Field(default=25, gt=0)
    short_break: int = Field(default=5, ge=0)
    long_break: int = Field(default=15, ge=0)
    intervals_count: int = Field(default=4, gt=0)
    duration_minutes: int = Field(gt=0)
    status: str = Field(default="planned", pattern=r"^(planned|in_progress|completed|cancelled)$")
    scheduled_at: datetime | None = None
class StudySessionUpdateRequest(StudySessionCreateRequest): pass

class PomodoroIntervalCreateRequest(StrictRequest):
    session_id: int = Field(gt=0)
    index_in_session: int = Field(gt=0)
    type: str = Field(pattern=r"^(work|short_break|long_break)$")
    planned_minutes: int = Field(gt=0)
    actual_minutes: int | None = Field(default=None, ge=0)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    @model_validator(mode="after")
    def valid_times(self):
        if self.started_at and self.finished_at and self.finished_at < self.started_at:
            raise ValueError("finished_at must be after started_at")
        return self
class PomodoroIntervalUpdateRequest(PomodoroIntervalCreateRequest): pass

class StudyTimeLogCreateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    subject_id: int | None = Field(default=None, gt=0)
    session_id: int | None = Field(default=None, gt=0)
    date: date
    minutes_studied: int = Field(default=0, ge=0)
    tasks_completed: int = Field(default=0, ge=0)
class StudyTimeLogUpdateRequest(StudyTimeLogCreateRequest): pass

class ActivityZoneCreateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    time_slot: str = Field(min_length=1, max_length=20)
    time_start: time
    time_end: time
    score: int = Field(default=0, ge=0)
    date: date
    @model_validator(mode="after")
    def valid_time_range(self):
        if self.time_end <= self.time_start:
            raise ValueError("time_end must be later than time_start")
        return self
class ActivityZoneUpdateRequest(ActivityZoneCreateRequest): pass

class InvitationCreateRequest(StrictRequest):
    code: str = Field(min_length=1, max_length=100)
    type: str = Field(pattern=r"^(parent|student)$")
    email: str | None = Field(default=None, max_length=255, pattern=EMAIL_PATTERN)
    created_by_user_id: int = Field(gt=0)
    target_user_id: int | None = Field(default=None, gt=0)
    status: str = Field(default="pending", pattern=r"^(pending|accepted|expired)$")
    expires_at: datetime | None = None
    accepted_at: datetime | None = None
class InvitationUpdateRequest(InvitationCreateRequest): pass

class ParentChildCreateRequest(StrictRequest):
    parent_id: int = Field(gt=0)
    child_id: int = Field(gt=0)
    @model_validator(mode="after")
    def different_users(self):
        if self.parent_id == self.child_id:
            raise ValueError("parent_id and child_id must differ")
        return self
class ParentChildUpdateRequest(ParentChildCreateRequest): pass

class UserAchievementCreateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    achievement_id: int = Field(gt=0)
    progress: int = Field(default=0, ge=0, le=100)
    unlocked_at: datetime | None = None
class UserAchievementUpdateRequest(StrictRequest):
    progress: int = Field(ge=0, le=100)
    unlocked_at: datetime | None = None

class UserInviteCodeCreateRequest(StrictRequest):
    user_id: int = Field(gt=0)
    code: str = Field(min_length=1, max_length=20)
    expires_at: datetime | None = None
class UserInviteCodeUpdateRequest(UserInviteCodeCreateRequest): pass

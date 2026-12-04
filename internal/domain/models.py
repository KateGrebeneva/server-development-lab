from datetime import date as Date
from datetime import datetime
from datetime import time as Time

from pydantic import BaseModel, Field

class User(BaseModel):
    id: int | None = None
    email: str
    password_hash: str = Field(exclude=True, repr=False)
    name: str
    role: str = "student"
    avatar_url: str | None = None
    theme: str = "light"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Subject(BaseModel):
    id: int | None = None
    user_id: int
    name: str
    color: str = "#7012CE"
    category: str | None = None
    time_studied_minutes: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Task(BaseModel):
    id: int | None = None
    subject_id: int
    title: str
    description: str | None = None
    priority: str = "medium"
    is_completed: bool = False
    due_date: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class StudySession(BaseModel):
    id: int | None = None
    user_id: int
    subject_id: int | None = None
    goal: str
    work_interval: int = 25
    short_break: int = 5
    long_break: int = 15
    intervals_count: int = 4
    duration_minutes: int
    status: str = "planned"
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Goal(BaseModel):
    id: int | None = None
    user_id: int
    title: str
    type: str
    target_value: int
    current_value: int = 0
    color: str | None = "#7012CE"
    is_completed: bool = False
    period_start: Date
    period_end: Date
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Achievement(BaseModel):
    id: int | None = None
    code: str
    title: str
    description: str | None = None
    icon_name: str | None = None
    color: str | None = None
    created_at: datetime | None = None


class PomodoroInterval(BaseModel):
    id: int | None = None
    session_id: int
    index_in_session: int
    type: str
    planned_minutes: int
    actual_minutes: int | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None


class StudyTimeLog(BaseModel):
    id: int | None = None
    user_id: int
    subject_id: int | None = None
    session_id: int | None = None
    date: Date
    minutes_studied: int = 0
    tasks_completed: int = 0
    created_at: datetime | None = None


class ActivityZone(BaseModel):
    id: int | None = None
    user_id: int
    time_slot: str
    time_start: Time
    time_end: Time
    score: int = 0
    date: Date
    created_at: datetime | None = None


class Invitation(BaseModel):
    id: int | None = None
    code: str
    type: str
    email: str | None = None
    created_by_user_id: int
    target_user_id: int | None = None
    status: str = "pending"
    expires_at: datetime | None = None
    created_at: datetime | None = None
    accepted_at: datetime | None = None


class ParentChild(BaseModel):
    id: int | None = None
    parent_id: int
    child_id: int
    created_at: datetime | None = None


class UserAchievement(BaseModel):
    user_id: int
    achievement_id: int
    progress: int = 0
    unlocked_at: datetime | None = None
    created_at: datetime | None = None


class UserInviteCode(BaseModel):
    id: int | None = None
    user_id: int
    code: str
    created_at: datetime | None = None
    expires_at: datetime | None = None

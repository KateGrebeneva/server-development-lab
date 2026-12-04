from typing import Any

from pydantic import BaseModel

from internal.domain import (
    Achievement,
    ActivityZone,
    Goal,
    Invitation,
    ErrNotFound,
    ParentChild,
    PomodoroInterval,
    StudyTimeLog,
    UserAchievement,
    UserInviteCode,
)
from internal.repository.postgres.db import (
    DBTX,
    normalize_page,
    rows_affected,
    translate_errors,
)


class PostgresEntityRepository:
    table: str = ""
    model: type[BaseModel] = BaseModel
    label: str = ""
    pk: tuple[str, ...] = ("id",)
    insert_cols: tuple[str, ...] = ()
    update_cols: tuple[str, ...] = ()
    # Условие "строка принадлежит пользователю $3" для фильтрации списков.
    owner_filter: str = "TRUE"
    touch_updated_at: bool = False
    order_by: str = "created_at DESC, id DESC"

    def __init__(self, db: DBTX) -> None:
        self._db = db

    @property
    def _select(self) -> str:
        return ", ".join(self.model.model_fields)

    def _where_pk(self, start: int = 1) -> str:
        return " AND ".join(f"{col} = ${start + i}" for i, col in enumerate(self.pk))

    def _check_key(self, key: tuple[Any, ...]) -> None:
        if len(key) != len(self.pk):
            raise ValueError(f"{self.table}: expected {len(self.pk)} key values")

    async def create(self, entity):
        cols = ", ".join(self.insert_cols)
        marks = ", ".join(f"${i}" for i in range(1, len(self.insert_cols) + 1))
        query = (
            f"INSERT INTO {self.table} ({cols}) VALUES ({marks}) RETURNING {self._select}"
        )
        values = [getattr(entity, col) for col in self.insert_cols]
        with translate_errors():
            row = await self._db.fetchrow(query, *values)
        return self.model(**dict(row))

    async def get(self, *key: Any):
        self._check_key(key)
        query = f"SELECT {self._select} FROM {self.table} WHERE {self._where_pk()}"
        with translate_errors():
            row = await self._db.fetchrow(query, *key)
        if row is None:
            raise ErrNotFound(f"{self.label} {'/'.join(map(str, key))}")
        return self.model(**dict(row))

    async def list(self, limit: int = 20, offset: int = 0, owner_id: int | None = None):
        limit, offset = normalize_page(limit, offset)
        query = (
            f"SELECT {self._select} FROM {self.table} "
            f"WHERE ($3::bigint IS NULL OR ({self.owner_filter})) "
            f"ORDER BY {self.order_by} LIMIT $1 OFFSET $2"
        )
        with translate_errors():
            rows = await self._db.fetch(query, limit, offset, owner_id)
        return [self.model(**dict(row)) for row in rows]

    async def update(self, entity):
        sets = [f"{col} = ${i}" for i, col in enumerate(self.update_cols, start=1)]
        if self.touch_updated_at:
            sets.append("updated_at = CURRENT_TIMESTAMP")
        key = tuple(getattr(entity, col) for col in self.pk)
        query = (
            f"UPDATE {self.table} SET {', '.join(sets)} "
            f"WHERE {self._where_pk(len(self.update_cols) + 1)} RETURNING {self._select}"
        )
        values = [getattr(entity, col) for col in self.update_cols]
        with translate_errors():
            row = await self._db.fetchrow(query, *values, *key)
        if row is None:
            raise ErrNotFound(f"{self.label} {'/'.join(map(str, key))}")
        return self.model(**dict(row))

    async def delete(self, *key: Any) -> None:
        self._check_key(key)
        query = f"DELETE FROM {self.table} WHERE {self._where_pk()}"
        with translate_errors():
            status = await self._db.execute(query, *key)
        if rows_affected(status) == 0:
            raise ErrNotFound(f"{self.label} {'/'.join(map(str, key))}")


class PostgresGoalRepository(PostgresEntityRepository):
    table = "goals"
    model = Goal
    label = "goal"
    insert_cols = (
        "user_id", "title", "type", "target_value", "current_value",
        "color", "is_completed", "period_start", "period_end",
    )
    update_cols = (
        "title", "type", "target_value", "current_value",
        "color", "is_completed", "period_start", "period_end",
    )
    owner_filter = "user_id = $3"
    touch_updated_at = True


class PostgresAchievementRepository(PostgresEntityRepository):
    table = "achievements"
    model = Achievement
    label = "achievement"
    insert_cols = ("code", "title", "description", "icon_name", "color")
    update_cols = insert_cols


class PostgresPomodoroIntervalRepository(PostgresEntityRepository):
    table = "pomodoro_intervals"
    model = PomodoroInterval
    label = "pomodoro interval"
    insert_cols = (
        "session_id", "index_in_session", "type", "planned_minutes",
        "actual_minutes", "started_at", "finished_at",
    )
    update_cols = insert_cols
    owner_filter = "session_id IN (SELECT id FROM study_sessions WHERE user_id = $3)"
    order_by = "session_id DESC, index_in_session ASC"

    async def list_by_session(self, session_id: int) -> list[PomodoroInterval]:
        query = (
            f"SELECT {self._select} FROM {self.table} "
            "WHERE session_id = $1 ORDER BY index_in_session"
        )
        with translate_errors():
            rows = await self._db.fetch(query, session_id)
        return [self.model(**dict(row)) for row in rows]


class PostgresStudyTimeLogRepository(PostgresEntityRepository):
    table = "study_time_logs"
    model = StudyTimeLog
    label = "study time log"
    insert_cols = (
        "user_id", "subject_id", "session_id", "date", "minutes_studied", "tasks_completed",
    )
    update_cols = (
        "subject_id", "session_id", "date", "minutes_studied", "tasks_completed",
    )
    owner_filter = "user_id = $3"
    order_by = "date DESC, id DESC"


class PostgresActivityZoneRepository(PostgresEntityRepository):
    table = "activity_zones"
    model = ActivityZone
    label = "activity zone"
    insert_cols = ("user_id", "time_slot", "time_start", "time_end", "score", "date")
    update_cols = ("time_slot", "time_start", "time_end", "score", "date")
    owner_filter = "user_id = $3"
    order_by = "date DESC, time_start ASC, id DESC"


class PostgresInvitationRepository(PostgresEntityRepository):
    table = "invitations"
    model = Invitation
    label = "invitation"
    insert_cols = (
        "code", "type", "email", "created_by_user_id", "target_user_id",
        "status", "expires_at", "accepted_at",
    )
    update_cols = (
        "code", "type", "email", "target_user_id", "status", "expires_at", "accepted_at",
    )
    owner_filter = "created_by_user_id = $3 OR target_user_id = $3"


class PostgresParentChildRepository(PostgresEntityRepository):
    table = "parent_children"
    model = ParentChild
    label = "parent-child link"
    insert_cols = ("parent_id", "child_id")
    update_cols = ("parent_id", "child_id")
    owner_filter = "parent_id = $3 OR child_id = $3"


class PostgresUserAchievementRepository(PostgresEntityRepository):
    table = "user_achievements"
    model = UserAchievement
    label = "user achievement"
    pk = ("user_id", "achievement_id")
    insert_cols = ("user_id", "achievement_id", "progress", "unlocked_at")
    update_cols = ("progress", "unlocked_at")
    owner_filter = "user_id = $3"
    order_by = "created_at DESC, user_id DESC, achievement_id DESC"


class PostgresUserInviteCodeRepository(PostgresEntityRepository):
    table = "user_invite_codes"
    model = UserInviteCode
    label = "user invite code"
    insert_cols = ("user_id", "code", "expires_at")
    update_cols = ("code", "expires_at")
    owner_filter = "user_id = $3"

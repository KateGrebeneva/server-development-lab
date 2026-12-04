from datetime import timedelta

import asyncpg

from internal.domain import Actor, ErrConflict, ErrInvalidInput, StudySession
from internal.repository.postgres import (
    PostgresStudySessionRepository,
    PostgresSubjectRepository,
    PostgresUserRepository,
    with_tx,
)
from internal.service.access import ensure_owner_or_admin, owner_scope


class StudySessionService:
    """Планирование учебных сессий без пересечения по времени.

    Пользователь управляет только своими сессиями, администратор — любыми.
    """

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool
        self._sessions = PostgresStudySessionRepository(pool)
        self._subjects = PostgresSubjectRepository(pool)

    async def schedule(self, session: StudySession, *, actor: Actor) -> StudySession:
        ensure_owner_or_admin(actor, session.user_id)
        if session.scheduled_at is None:
            raise ErrInvalidInput("scheduled_at is required")
        if session.subject_id is not None and not actor.is_admin:
            # Нельзя привязать сессию к чужому предмету.
            subject = await self._subjects.get_by_id(session.subject_id)
            ensure_owner_or_admin(actor, subject.user_id)
        start = session.scheduled_at
        end = start + timedelta(minutes=session.duration_minutes)

        async def operation(tx: asyncpg.Connection) -> StudySession:
            users = PostgresUserRepository(tx)
            sessions = PostgresStudySessionRepository(tx)

            await users.lock(session.user_id)
            if await sessions.has_overlap(session.user_id, start, end):
                raise ErrConflict("study session overlaps with another session")
            return await sessions.create(session)

        return await with_tx(self._pool, operation)

    async def get(self, session_id: int, *, actor: Actor) -> StudySession:
        session = await self._sessions.get_by_id(session_id)
        ensure_owner_or_admin(actor, session.user_id)
        return session

    async def list(self, limit: int = 20, offset: int = 0, *, actor: Actor) -> list[StudySession]:
        return await self._sessions.list(limit, offset, owner_scope(actor))

    async def delete(self, session_id: int, *, actor: Actor) -> None:
        await self.get(session_id, actor=actor)
        await self._sessions.delete(session_id)

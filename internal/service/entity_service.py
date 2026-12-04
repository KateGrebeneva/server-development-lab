from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from internal.domain import Actor, ErrForbidden, PomodoroInterval
from internal.service.access import (
    FOREIGN_RESOURCE,
    ensure_admin,
    ensure_owner_or_admin,
    owner_scope,
)

OwnersFn = Callable[[Any], Awaitable[set[int]]]
RefOwnerFn = Callable[[int], Awaitable[int | None]]


@dataclass(frozen=True)
class EntityPolicy:
    readers: OwnersFn | None = None
    writers: OwnersFn | None = None
    refs: tuple[tuple[str, RefOwnerFn], ...] = field(default_factory=tuple)


def owned_by(*attrs: str) -> OwnersFn:
    """Владельцы записи — значения перечисленных полей (пустые значения пропускаются)."""

    async def owners(entity: Any) -> set[int]:
        values = (getattr(entity, attr) for attr in attrs)
        return {value for value in values if value is not None}

    return owners


class EntityService:
    def __init__(self, repo, policy: EntityPolicy) -> None:
        self._repo = repo
        self._policy = policy

    async def create(self, entity, *, actor: Actor):
        await self._authorize_write(actor, entity)
        await self._check_refs(actor, entity)
        return await self._repo.create(entity)

    async def get(self, *key: Any, actor: Actor):
        item = await self._repo.get(*key)
        await self._authorize_read(actor, item)
        return item

    async def list(self, limit: int = 20, offset: int = 0, *, actor: Actor):
        scope = None if self._policy.readers is None else owner_scope(actor)
        return await self._repo.list(max(1, min(limit, 100)), max(0, offset), scope)

    async def update(self, entity, *key: Any, actor: Actor):
        existing = await self._repo.get(*key)  # сначала 404, потом 403
        await self._authorize_write(actor, existing)
        # Новое состояние тоже должно принадлежать пользователю: запись нельзя «передать» другому.
        await self._authorize_write(actor, entity)
        await self._check_refs(actor, entity)
        return await self._repo.update(entity)

    async def delete(self, *key: Any, actor: Actor) -> None:
        existing = await self._repo.get(*key)
        await self._authorize_write(actor, existing)
        await self._repo.delete(*key)

    async def _authorize_read(self, actor: Actor, item) -> None:
        if actor.is_admin or self._policy.readers is None:
            return
        ensure_owner_or_admin(actor, *await self._policy.readers(item))

    async def _authorize_write(self, actor: Actor, item) -> None:
        if actor.is_admin:
            return
        if self._policy.writers is None:
            ensure_admin(actor)
        ensure_owner_or_admin(actor, *await self._policy.writers(item))

    async def _check_refs(self, actor: Actor, entity) -> None:
        if actor.is_admin:
            return
        for attr, owner_of in self._policy.refs:
            value = getattr(entity, attr)
            if value is None:
                continue
            if await owner_of(value) != actor.user_id:
                raise ErrForbidden(FOREIGN_RESOURCE)


class PomodoroIntervalService(EntityService):
    """Интервалы Pomodoro: владелец определяется через учебную сессию."""

    def __init__(self, repo, policy: EntityPolicy, sessions) -> None:
        super().__init__(repo, policy)
        self._sessions = sessions

    async def list_by_session(self, session_id: int, *, actor: Actor) -> list[PomodoroInterval]:
        session = await self._sessions.get_by_id(session_id)
        ensure_owner_or_admin(actor, session.user_id)
        return await self._repo.list_by_session(session_id)

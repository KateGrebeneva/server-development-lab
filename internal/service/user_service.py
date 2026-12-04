import asyncio

from internal.auth import PasswordHasher
from internal.domain import Actor, ErrForbidden, User
from internal.repository.repository import UserRepository
from internal.service.access import ensure_admin, ensure_owner_or_admin


class UserService:

    def __init__(self, users: UserRepository, hasher: PasswordHasher) -> None:
        self._users = users
        self._hasher = hasher

    async def create(
        self,
        *,
        email: str,
        password: str,
        name: str,
        role: str,
        avatar_url: str | None,
        theme: str,
        actor: Actor,
    ) -> User:
        ensure_admin(actor)
        password_hash = await asyncio.to_thread(self._hasher.hash, password)
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            name=name.strip(),
            role=role,
            avatar_url=avatar_url,
            theme=theme,
        )
        return await self._users.create(user)

    async def list(self, limit: int = 20, offset: int = 0, *, actor: Actor) -> list[User]:
        ensure_admin(actor)
        return await self._users.list(max(1, min(limit, 100)), max(0, offset))

    async def get(self, user_id: int, *, actor: Actor) -> User:
        ensure_owner_or_admin(actor, user_id)
        return await self._users.get_by_id(user_id)

    async def get_by_email(self, email: str, *, actor: Actor) -> User:
        # Поиск по email позволил бы перебирать чужие учётные записи.
        ensure_admin(actor)
        return await self._users.get_by_email(email.strip().lower())

    async def update(
        self,
        user_id: int,
        *,
        email: str,
        name: str,
        role: str,
        avatar_url: str | None,
        theme: str,
        actor: Actor,
    ) -> User:
        ensure_owner_or_admin(actor, user_id)
        user = await self._users.get_by_id(user_id)
        if role != user.role and not actor.is_admin:
            raise ErrForbidden("only admin can change user role")
        user.email = email.strip().lower()
        user.name = name.strip()
        user.role = role
        user.avatar_url = avatar_url
        user.theme = theme
        return await self._users.update(user)

    async def delete(self, user_id: int, *, actor: Actor) -> None:
        ensure_owner_or_admin(actor, user_id)
        await self._users.delete(user_id)

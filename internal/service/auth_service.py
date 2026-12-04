import asyncio
from dataclasses import dataclass

from internal.auth import JwtProvider, PasswordHasher
from internal.domain import (
    ErrAlreadyExists,
    ErrInvalidInput,
    ErrNotFound,
    ErrUnauthorized,
    User,
)
from internal.repository.repository import UserRepository

SELF_REGISTER_ROLES = frozenset({"student", "parent", "teacher"})
INVALID_CREDENTIALS = "invalid email or password"


@dataclass(frozen=True)
class AuthResult:
    access_token: str
    token_type: str
    expires_in: int


class AuthService:
    """Регистрация и вход: хэширование паролей и выпуск JWT."""

    def __init__(
        self, users: UserRepository, hasher: PasswordHasher, jwt: JwtProvider
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._jwt = jwt
        self._dummy_hash = hasher.hash("studly-dummy-password")

    async def register(
        self, *, email: str, password: str, name: str, role: str = "student"
    ) -> User:
        if role not in SELF_REGISTER_ROLES:
            raise ErrInvalidInput("role must be student, parent or teacher")
        email = email.strip().lower()
        try:
            await self._users.get_by_email(email)
        except ErrNotFound:
            pass
        else:
            raise ErrAlreadyExists("email is already registered")

        password_hash = await asyncio.to_thread(self._hasher.hash, password)
        user = User(email=email, password_hash=password_hash, name=name.strip(), role=role)
        return await self._users.create(user)

    async def login(self, *, email: str, password: str) -> AuthResult:
        try:
            user: User | None = await self._users.get_by_email(email.strip().lower())
        except ErrNotFound:
            user = None

        password_hash = user.password_hash if user is not None else self._dummy_hash
        password_ok = await asyncio.to_thread(self._hasher.verify, password, password_hash)
        if user is None or not password_ok:
            raise ErrUnauthorized(INVALID_CREDENTIALS)

        token = self._jwt.generate(user.id, user.role)
        return AuthResult(
            access_token=token, token_type="Bearer", expires_in=self._jwt.ttl_seconds
        )

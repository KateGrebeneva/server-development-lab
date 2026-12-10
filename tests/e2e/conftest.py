"""Фикстуры сквозных тестов: настоящее приложение (cmd.app.main) + настоящий PostgreSQL.

Нужна переменная TEST_DATABASE_URL (в Docker её задаёт сервис tests из docker-compose.yml).
База должна быть с применёнными миграциями. Без переменной тесты пропускаются.
"""
import importlib
import os
import uuid
from dataclasses import dataclass
from urllib.parse import unquote, urlparse

import httpx
import pytest

from internal.auth import BcryptPasswordHasher
from internal.domain import User

PASSWORD = "StrongPass123"
EMAIL_PREFIX = "e2e-"


def _apply_db_env(dsn: str) -> None:
    """Config приложения читает DB_* из окружения, поэтому раскладываем DSN по переменным."""
    url = urlparse(dsn)
    os.environ["DB_HOST"] = url.hostname or "localhost"
    os.environ["DB_PORT"] = str(url.port or 5432)
    os.environ["DB_USER"] = unquote(url.username or "")
    os.environ["DB_PASSWORD"] = unquote(url.password or "")
    os.environ["DB_NAME"] = (url.path or "/").lstrip("/")
    os.environ.setdefault("JWT_SECRET", "e2e-test-secret-with-at-least-32-characters")


def unique_email() -> str:
    return f"{EMAIL_PREFIX}{uuid.uuid4().hex[:12]}@example.com"


@dataclass
class Api:
    client: httpx.AsyncClient
    app: object

    async def register_and_login(self, email: str | None = None) -> tuple[int, dict]:
        """Регистрирует студента, входит и возвращает (user_id, заголовки с токеном)."""
        email = email or unique_email()
        created = await self.client.post("/api/v1/auth/register", json={
            "email": email, "password": PASSWORD, "name": "E2E Student"})
        assert created.status_code == 201, created.text
        return created.json()["id"], await self.login(email)

    async def login(self, email: str) -> dict:
        response = await self.client.post("/api/v1/auth/login",
                                          json={"email": email, "password": PASSWORD})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['accessToken']}"}

    async def make_admin(self) -> dict:
        """Администратора нельзя зарегистрировать через API, поэтому создаём его через репозиторий."""
        email = unique_email()
        await self.app.state.user_repo.create(User(
            email=email, name="E2E Admin", role="admin",
            password_hash=BcryptPasswordHasher(rounds=4).hash(PASSWORD)))
        return await self.login(email)


@pytest.fixture
async def api():
    dsn = os.getenv("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("TEST_DATABASE_URL is not set")
    _apply_db_env(dsn)
    main = importlib.import_module("cmd.app.main")
    app = main.app
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            try:
                yield Api(client=client, app=app)
            finally:
                # каскадно удаляются предметы, задачи и учебные сессии тестовых пользователей
                await app.state.db_pool.execute(
                    "DELETE FROM users WHERE email LIKE $1", f"{EMAIL_PREFIX}%@example.com")

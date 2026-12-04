import time

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from internal.auth import BcryptPasswordHasher, JwtProvider
from internal.controller.auth_controller import create_auth_router
from internal.controller.crud_controller import create_crud_router
from internal.controller.entity_controller import create_entity_router
from internal.controller.errors import register_error_handlers
from internal.domain import ErrAlreadyExists, ErrNotFound, User
from internal.service.auth_service import AuthService
from internal.service.entity_service import EntityPolicy, EntityService
from internal.service.subject_service import SubjectService
from internal.service.user_service import UserService

SECRET = "test-secret-key-with-at-least-32-characters"
PASSWORD = "password123"


class FakeUserRepository:
    def __init__(self):
        self.items: dict[int, User] = {}

    async def create(self, user):
        if any(u.email == user.email for u in self.items.values()):
            raise ErrAlreadyExists("users_email_key")
        user.id = len(self.items) + 1
        self.items[user.id] = user
        return user

    async def get_by_id(self, user_id):
        if user_id not in self.items:
            raise ErrNotFound(f"user {user_id}")
        return self.items[user_id]

    async def get_by_email(self, email):
        for user in self.items.values():
            if user.email == email:
                return user
        raise ErrNotFound("user with this email")

    async def list(self, limit=20, offset=0):
        return list(self.items.values())[offset:offset + limit]

    async def update(self, user):
        self.items[user.id] = user
        return user

    async def delete(self, user_id):
        if user_id not in self.items:
            raise ErrNotFound(f"user {user_id}")
        del self.items[user_id]


class FakeRepository:
    """Минимальный in-memory репозиторий с id-ключом (предметы, достижения)."""

    def __init__(self, id_method="get_by_id"):
        self.items = {}
        self._next = 1
        setattr(self, id_method, self._get)

    async def create(self, entity):
        entity.id = self._next
        self._next += 1
        self.items[entity.id] = entity
        return entity

    async def _get(self, item_id):
        if item_id not in self.items:
            raise ErrNotFound(f"item {item_id}")
        return self.items[item_id]

    async def get(self, item_id):
        return await self._get(item_id)

    async def list(self, limit=20, offset=0, owner_id=None):
        rows = [
            i for i in self.items.values()
            if owner_id is None or getattr(i, "user_id", None) == owner_id
        ]
        return rows[offset:offset + limit]

    async def update(self, entity):
        self.items[entity.id] = entity
        return entity

    async def delete(self, item_id):
        if item_id not in self.items:
            raise ErrNotFound(f"item {item_id}")
        del self.items[item_id]


@pytest.fixture(scope="module")
def hasher():
    return BcryptPasswordHasher(rounds=4)  # быстро для тестов


@pytest.fixture
def ctx(hasher):
    users = FakeUserRepository()
    subjects = FakeRepository("get_by_id")
    achievements = FakeRepository("get")
    provider = JwtProvider(SECRET, ttl_seconds=3600)

    app = FastAPI()
    register_error_handlers(app)
    app.state.jwt = provider
    app.state.user_repo = users
    app.state.auth_service = AuthService(users, hasher, provider)
    app.state.user_service = UserService(users, hasher)
    app.state.subject_service = SubjectService(subjects)
    app.state.achievement_service = EntityService(
        achievements, EntityPolicy(readers=None, writers=None)
    )
    app.include_router(create_auth_router(), prefix="/api/v1")
    app.include_router(create_crud_router(), prefix="/api/v1")
    app.include_router(create_entity_router(), prefix="/api/v1")
    client = TestClient(app, raise_server_exceptions=False)
    return client, users, hasher


def register(client, email, role="student"):
    return client.post("/api/v1/auth/register", json={
        "email": email, "password": PASSWORD, "name": "Тест", "role": role,
    })


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def token_of(client, email):
    return login(client, email).json()["accessToken"]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def make_admin(users, hasher, email="admin@example.com"):
    await users.create(User(
        email=email, password_hash=hasher.hash(PASSWORD), name="Admin", role="admin"
    ))


def new_user(client, email):
    """Регистрирует студента и возвращает (id, заголовки с токеном)."""
    user_id = register(client, email).json()["id"]
    return user_id, bearer(token_of(client, email))


def new_admin(ctx, email="admin@example.com"):
    client, users, hasher = ctx
    import asyncio
    asyncio.run(make_admin(users, hasher, email))
    return bearer(token_of(client, email))


# ---------- П1, П4: успешные регистрация и вход ----------

def test_register_and_login_success(ctx):
    client, _, _ = ctx
    response = register(client, "student@example.com")
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "student@example.com"
    assert body["role"] == "student"
    assert "password" not in body and "password_hash" not in body
    assert "password" not in response.text.lower().replace("password123", "")

    response = login(client, "student@example.com")
    assert response.status_code == 200
    auth = response.json()
    assert auth["tokenType"] == "Bearer" and auth["expiresIn"] == 3600
    payload = jwt.decode(auth["accessToken"], SECRET, algorithms=["HS256"])
    assert payload["sub"] == str(body["id"]) and payload["role"] == "student"
    assert "password" not in payload


def test_password_is_stored_as_bcrypt_hash(ctx):
    client, users, _ = ctx
    register(client, "student@example.com")
    stored = users.items[1].password_hash
    assert stored.startswith("$2") and stored != PASSWORD


# ---------- П2, П3: дубликат email и общее сообщение при ошибке входа ----------

def test_duplicate_email_returns_409_conflict(ctx):
    client, _, _ = ctx
    assert register(client, "student@example.com").status_code == 201
    response = register(client, "Student@Example.com")  # регистр не должен обходить уникальность
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_login_failure_gives_same_401_for_wrong_password_and_unknown_email(ctx):
    client, _, _ = ctx
    register(client, "student@example.com")
    wrong_password = login(client, "student@example.com", "wrong-password")
    unknown_email = login(client, "nobody@example.com")
    for response in (wrong_password, unknown_email):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]
    assert wrong_password.headers["WWW-Authenticate"] == "Bearer"


def test_register_validation_and_no_self_assigned_admin(ctx):
    client, _, _ = ctx
    short = client.post("/api/v1/auth/register", json={
        "email": "a@example.com", "password": "short", "name": "A"})
    assert short.status_code == 400
    assert register(client, "evil@example.com", role="admin").status_code == 400


# ---------- П5, П6: нет токена / плохой токен -> 401 ----------

@pytest.mark.parametrize("path", ["/subjects", "/users", "/achievements", "/goals", "/tasks"])
def test_protected_endpoints_without_token_return_401(ctx, path):
    client, _, _ = ctx
    response = client.get(f"/api/v1{path}")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_broken_expired_and_foreign_tokens_return_401(ctx):
    client, _, _ = ctx
    expired = jwt.encode(
        {"sub": "1", "role": "admin", "iat": int(time.time()) - 100, "exp": int(time.time()) - 50},
        SECRET, algorithm="HS256")
    forged = JwtProvider("x" * 40).generate(1, "admin")
    for token in ("invalid.token", expired, forged):
        response = client.get("/api/v1/subjects", headers=bearer(token))
        assert response.status_code == 401, token
        assert response.json()["error"]["code"] == "UNAUTHORIZED"
    basic = client.get("/api/v1/subjects", headers={"Authorization": "Basic YTpi"})
    assert basic.status_code == 401


# ---------- П7, П8: RBAC ----------

def test_user_role_cannot_call_admin_endpoint_but_admin_can(ctx):
    client, _, _ = ctx
    _, user_headers = new_user(client, "student@example.com")
    admin_headers = new_admin(ctx)
    payload = {"code": "first", "title": "Первое достижение"}

    forbidden = client.post("/api/v1/achievements", json=payload, headers=user_headers)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    created = client.post("/api/v1/achievements", json=payload, headers=admin_headers)
    assert created.status_code == 201

    # Чтение справочника доступно любому аутентифицированному пользователю.
    assert client.get("/api/v1/achievements", headers=user_headers).status_code == 200


def test_user_list_is_admin_only_and_never_exposes_password(ctx):
    client, _, _ = ctx
    _, user_headers = new_user(client, "student@example.com")
    admin_headers = new_admin(ctx)
    assert client.get("/api/v1/users", headers=user_headers).status_code == 403
    response = client.get("/api/v1/users", headers=admin_headers)
    assert response.status_code == 200
    assert "password" not in response.text.replace("password123", "")


def test_user_cannot_change_own_role(ctx):
    client, _, _ = ctx
    user_id, headers = new_user(client, "student@example.com")
    body = {"email": "student@example.com", "name": "Тест", "role": "admin", "theme": "light"}
    response = client.put(f"/api/v1/users/{user_id}", json=body, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


# ---------- П9: чужой ресурс -> 403 ----------

def test_user_cannot_access_foreign_subject(ctx):
    client, _, _ = ctx
    alice_id, alice = new_user(client, "alice@example.com")
    bob_id, bob = new_user(client, "bob@example.com")

    created = client.post("/api/v1/subjects", json={"user_id": alice_id, "name": "Математика"},
                          headers=alice)
    assert created.status_code == 201
    url = f"/api/v1/subjects/{created.json()['id']}"

    assert client.get(url, headers=alice).status_code == 200
    for method, kwargs in (
        ("get", {}),
        ("put", {"json": {"user_id": bob_id, "name": "Взлом", "color": "#7012CE"}}),
        ("delete", {}),
    ):
        response = getattr(client, method)(url, headers=bob, **kwargs)
        assert response.status_code == 403, method
        assert response.json()["error"]["code"] == "FORBIDDEN"

    # Нельзя создавать записи от имени другого пользователя.
    spoofed = client.post("/api/v1/subjects", json={"user_id": alice_id, "name": "X"}, headers=bob)
    assert spoofed.status_code == 403

    # Список содержит только свои записи, а admin видит всё.
    assert client.get("/api/v1/subjects", headers=bob).json() == []
    assert len(client.get("/api/v1/subjects", headers=alice).json()) == 1
    admin_headers = new_admin(ctx)
    assert client.get(url, headers=admin_headers).status_code == 200
    assert client.delete(url, headers=admin_headers).status_code == 204


def test_user_cannot_read_foreign_profile(ctx):
    client, _, _ = ctx
    alice_id, alice = new_user(client, "alice@example.com")
    bob_id, bob = new_user(client, "bob@example.com")
    assert client.get(f"/api/v1/users/{alice_id}", headers=bob).status_code == 403
    own = client.get(f"/api/v1/users/{alice_id}", headers=alice)
    assert own.status_code == 200 and "password_hash" not in own.json()

import pytest

from internal.auth import BcryptPasswordHasher, JwtProvider
from internal.domain import ErrAlreadyExists, ErrInvalidInput, ErrNotFound, ErrUnauthorized, User
from internal.service.auth_service import AuthService

PASSWORD = "StrongPass123"


class FakeUsers:
    def __init__(self):
        self.items: list[User] = []

    async def create(self, user):
        user.id = len(self.items) + 1
        self.items.append(user)
        return user

    async def get_by_email(self, email):
        for user in self.items:
            if user.email == email:
                return user
        raise ErrNotFound("user")


@pytest.fixture
def parts():
    users = FakeUsers()
    jwt = JwtProvider("unit-test-secret-with-at-least-32-chars", ttl_seconds=60)
    return AuthService(users, BcryptPasswordHasher(rounds=4), jwt), users, jwt


async def test_register_normalizes_email_and_hashes_password(parts):
    service, users, _ = parts
    user = await service.register(email="  Student@Example.COM ", password=PASSWORD, name=" Иван ")
    assert user.email == "student@example.com" and user.name == "Иван"
    assert user.password_hash != PASSWORD and user.password_hash.startswith("$2")


async def test_register_rejects_admin_role_and_duplicate_email(parts):
    service, _, _ = parts
    with pytest.raises(ErrInvalidInput):
        await service.register(email="a@example.com", password=PASSWORD, name="A", role="admin")
    await service.register(email="a@example.com", password=PASSWORD, name="A")
    with pytest.raises(ErrAlreadyExists):
        await service.register(email="A@example.com", password=PASSWORD, name="A")


async def test_login_issues_token_with_user_id_and_role(parts):
    service, _, jwt = parts
    user = await service.register(email="a@example.com", password=PASSWORD, name="A", role="teacher")
    result = await service.login(email="a@example.com", password=PASSWORD)
    claims = jwt.parse(result.access_token)
    assert (claims.user_id, claims.role) == (user.id, "teacher")
    assert result.token_type == "Bearer" and result.expires_in == 60


async def test_login_failure_is_indistinguishable_for_wrong_password_and_unknown_email(parts):
    service, _, _ = parts
    await service.register(email="a@example.com", password=PASSWORD, name="A")
    with pytest.raises(ErrUnauthorized) as wrong:
        await service.login(email="a@example.com", password="wrong-password")
    with pytest.raises(ErrUnauthorized) as unknown:
        await service.login(email="nobody@example.com", password=PASSWORD)
    assert str(wrong.value) == str(unknown.value)

import time

import jwt as pyjwt
import pytest

from internal.auth import JwtProvider, TokenError

SECRET = "unit-test-secret-with-at-least-32-chars"


def test_round_trip_returns_user_id_and_role():
    provider = JwtProvider(SECRET, ttl_seconds=60)
    claims = provider.parse(provider.generate(7, "admin"))
    assert (claims.user_id, claims.role) == (7, "admin")


def test_token_signed_with_other_secret_is_rejected():
    token = JwtProvider("x" * 40).generate(1, "admin")
    with pytest.raises(TokenError):
        JwtProvider(SECRET).parse(token)


def test_expired_token_is_rejected():
    now = int(time.time())
    token = pyjwt.encode({"sub": "1", "role": "student", "iat": now - 100, "exp": now - 10},
                         SECRET, algorithm="HS256")
    with pytest.raises(TokenError):
        JwtProvider(SECRET).parse(token)


def test_token_does_not_contain_password_or_email():
    token = JwtProvider(SECRET).generate(1, "student")
    payload = pyjwt.decode(token, SECRET, algorithms=["HS256"])
    assert set(payload) == {"sub", "role", "iat", "exp"}


def test_provider_rejects_empty_secret_and_non_positive_ttl():
    with pytest.raises(ValueError):
        JwtProvider("")
    with pytest.raises(ValueError):
        JwtProvider(SECRET, ttl_seconds=0)

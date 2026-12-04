import time
from dataclasses import dataclass

import jwt

ALGORITHM = "HS256"


class TokenError(Exception):
    """Токен отсутствует, повреждён, просрочен или подписан другим ключом."""
@dataclass(frozen=True)
class Claims:
    user_id: int
    role: str


class JwtProvider:
    def __init__(self, secret: str, ttl_seconds: int = 3600) -> None:
        if not secret:
            raise ValueError("JWT secret must not be empty")
        if ttl_seconds <= 0:
            raise ValueError("JWT ttl must be positive")
        self._secret = secret
        self._ttl = ttl_seconds

    @property
    def ttl_seconds(self) -> int:
        return self._ttl

    def generate(self, user_id: int, role: str) -> str:
        now = int(time.time())
        payload = {
            "sub": str(user_id),
            "role": role,
            "iat": now,
            "exp": now + self._ttl,
        }
        return jwt.encode(payload, self._secret, algorithm=ALGORITHM)

    def parse(self, token: str) -> Claims:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                options={"require": ["exp", "iat", "sub"]},
            )
            user_id = int(payload["sub"])
            role = payload["role"]
        except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
            raise TokenError("invalid or expired token") from exc
        if not isinstance(role, str) or not role or user_id <= 0:
            raise TokenError("invalid token claims")
        return Claims(user_id=user_id, role=role)

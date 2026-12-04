"""Аутентификация (Bearer JWT) и проверка ролей для маршрутов FastAPI."""
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from internal.auth import TokenError
from internal.domain import Actor, ErrForbidden, ErrUnauthorized

# auto_error=False: ошибку формируем сами, чтобы ответ был в едином формате ЛР 8.
# scheme_name совпадает с именем схемы безопасности в openapi.yaml.
_bearer = HTTPBearer(auto_error=False, scheme_name="bearerAuth", bearerFormat="JWT")


async def authenticate(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Actor:
    """Проверяет заголовок Authorization: Bearer <token>.

    Подпись и срок действия проверяет JwtProvider. Данные пользователя (userId и role)
    кладутся в контекст запроса (request.state.actor) и возвращаются как Actor,
    который контроллеры передают в сервисы.
    """
    if credentials is None:
        raise ErrUnauthorized("missing or malformed Authorization header")
    try:
        claims = request.app.state.jwt.parse(credentials.credentials)
    except TokenError as exc:
        raise ErrUnauthorized("invalid or expired token") from exc
    actor = Actor(user_id=claims.user_id, role=claims.role)
    request.state.actor = actor
    return actor


def require_roles(*roles: str):
    """RBAC: пропускает только пользователей с одной из перечисленных ролей (иначе 403)."""

    async def dependency(actor: Actor = Depends(authenticate)) -> Actor:
        if actor.role not in roles:
            raise ErrForbidden("insufficient role for this operation")
        return actor

    return dependency


require_admin = require_roles("admin")

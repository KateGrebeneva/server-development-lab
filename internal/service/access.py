from internal.domain import Actor, ErrForbidden

FOREIGN_RESOURCE = "access denied to another user's resource"


def ensure_admin(actor: Actor) -> None:
    if not actor.is_admin:
        raise ErrForbidden("admin role required")


def ensure_owner_or_admin(actor: Actor, *owner_ids: int | None) -> None:
    """Пропускает администратора или пользователя, чей id входит в owner_ids."""
    if actor.is_admin or actor.user_id in owner_ids:
        return
    raise ErrForbidden(FOREIGN_RESOURCE)


def owner_scope(actor: Actor) -> int | None:
    """Для фильтрации списков: None (все записи) только у администратора."""
    return None if actor.is_admin else actor.user_id

import pytest

from internal.domain import Actor, ErrForbidden
from internal.service.access import ensure_admin, ensure_owner_or_admin, owner_scope

ADMIN = Actor(user_id=1, role="admin")
OWNER = Actor(user_id=5, role="student")
STRANGER = Actor(user_id=6, role="student")


def test_owner_and_admin_pass_but_stranger_is_forbidden():
    ensure_owner_or_admin(OWNER, 5)
    ensure_owner_or_admin(ADMIN, 5)
    with pytest.raises(ErrForbidden):
        ensure_owner_or_admin(STRANGER, 5)


def test_owner_check_accepts_any_of_several_owner_ids():
    ensure_owner_or_admin(OWNER, 1, 5, None)
    with pytest.raises(ErrForbidden):
        ensure_owner_or_admin(OWNER, None, 9)


def test_only_admin_passes_admin_check():
    ensure_admin(ADMIN)
    with pytest.raises(ErrForbidden):
        ensure_admin(OWNER)


def test_owner_scope_limits_lists_to_own_records_except_admin():
    assert owner_scope(OWNER) == 5
    assert owner_scope(ADMIN) is None

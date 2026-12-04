from dataclasses import dataclass

from internal.service.entity_service import (
    EntityPolicy,
    EntityService,
    PomodoroIntervalService,
    owned_by,
)


@dataclass(frozen=True)
class EntityServices:
    goals: EntityService
    achievements: EntityService
    pomodoro_intervals: PomodoroIntervalService
    study_time_logs: EntityService
    activity_zones: EntityService
    invitations: EntityService
    parent_children: EntityService
    user_achievements: EntityService
    user_invite_codes: EntityService


def build_entity_services(
    *,
    subjects,
    sessions,
    goals,
    achievements,
    intervals,
    time_logs,
    zones,
    invitations,
    parent_children,
    user_achievements,
    invite_codes,
) -> EntityServices:
    """subjects и sessions нужны для определения владельца связанных записей."""

    async def subject_owner(subject_id: int) -> int | None:
        return (await subjects.get_by_id(subject_id)).user_id

    async def session_owner(session_id: int) -> int | None:
        return (await sessions.get_by_id(session_id)).user_id

    async def interval_owners(interval) -> set[int]:
        return {await session_owner(interval.session_id)}

    own = owned_by("user_id")
    own_policy = EntityPolicy(readers=own, writers=own)
    interval_policy = EntityPolicy(readers=interval_owners, writers=interval_owners)

    return EntityServices(
        # Цели, логи времени, зоны активности и коды приглашений видит и меняет только владелец.
        goals=EntityService(goals, own_policy),
        study_time_logs=EntityService(
            time_logs,
            EntityPolicy(
                readers=own,
                writers=own,
                refs=(("subject_id", subject_owner), ("session_id", session_owner)),
            ),
        ),
        activity_zones=EntityService(zones, own_policy),
        user_invite_codes=EntityService(invite_codes, own_policy),
        # Справочник достижений читают все, меняет только admin.
        achievements=EntityService(achievements, EntityPolicy(readers=None, writers=None)),
        # Прогресс по достижениям считает система: пользователь только читает свой.
        user_achievements=EntityService(
            user_achievements, EntityPolicy(readers=own, writers=None)
        ),
        pomodoro_intervals=PomodoroIntervalService(intervals, interval_policy, sessions),
        # Приглашение читают создатель и адресат, меняет и удаляет только создатель.
        invitations=EntityService(
            invitations,
            EntityPolicy(
                readers=owned_by("created_by_user_id", "target_user_id"),
                writers=owned_by("created_by_user_id"),
            ),
        ),
        # Связь родитель–ребёнок видят обе стороны, создаёт и удаляет родитель.
        parent_children=EntityService(
            parent_children,
            EntityPolicy(
                readers=owned_by("parent_id", "child_id"),
                writers=owned_by("parent_id"),
            ),
        ),
    )

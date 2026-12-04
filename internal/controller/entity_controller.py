"""Защищённые REST-маршруты для остальных таблиц БД.

Для каждой сущности: POST, GET (список), GET по id, PUT, DELETE. Права:
  * без токена — 401 (зависимость authenticate на всём роутере);
  * admin_write=True — изменять может только admin (403 для остальных);
  * чужие записи недоступны обычному пользователю (403) — это проверяют сервисы.
"""
from fastapi import APIRouter, Depends, Path, Query, Request, Response, status

from internal.controller.entity_dto import (
    AchievementCreateRequest,
    AchievementUpdateRequest,
    ActivityZoneCreateRequest,
    ActivityZoneUpdateRequest,
    GoalCreateRequest,
    GoalUpdateRequest,
    InvitationCreateRequest,
    InvitationUpdateRequest,
    ParentChildCreateRequest,
    ParentChildUpdateRequest,
    PomodoroIntervalCreateRequest,
    PomodoroIntervalUpdateRequest,
    StudyTimeLogCreateRequest,
    StudyTimeLogUpdateRequest,
    UserAchievementCreateRequest,
    UserAchievementUpdateRequest,
    UserInviteCodeCreateRequest,
    UserInviteCodeUpdateRequest,
)
from internal.controller.errors import (
    ALREADY_EXISTS,
    CONFLICT,
    FORBIDDEN,
    INVALID_INPUT,
    NOT_FOUND,
    UNAUTHORIZED,
)
from internal.controller.security import authenticate, require_admin
from internal.domain import (
    Achievement,
    ActivityZone,
    Actor,
    Goal,
    Invitation,
    ParentChild,
    PomodoroInterval,
    StudyTimeLog,
    UserAchievement,
    UserInviteCode,
)

WRITE_ERRORS = {**NOT_FOUND, **ALREADY_EXISTS, **CONFLICT, **INVALID_INPUT}


def _add_crud(
    router: APIRouter,
    *,
    path: str,
    tag: str,
    service: str,
    model,
    create_dto,
    update_dto,
    admin_write: bool = False,
) -> None:
    """Добавляет пять стандартных маршрутов для сущности с числовым id."""
    write_deps = [Depends(require_admin)] if admin_write else []
    who = "только admin" if admin_write else "свои записи; admin — любые"

    @router.post(path, status_code=201, tags=[tag], name=f"create_{service}",
                 summary=f"Создать запись ({who})", response_model=model,
                 dependencies=write_deps, responses=WRITE_ERRORS)
    async def create(body: create_dto, request: Request, response: Response,
                     actor: Actor = Depends(authenticate)):
        item = await getattr(request.app.state, service).create(
            model(**body.model_dump()), actor=actor
        )
        response.headers["Location"] = f"/api/v1{path}/{item.id}"
        return item

    @router.get(path, tags=[tag], name=f"list_{service}",
                summary="Список записей (свои; admin — все)",
                response_model=list[model])
    async def list_items(request: Request, limit: int = Query(20, ge=1, le=100),
                         offset: int = Query(0, ge=0),
                         actor: Actor = Depends(authenticate)):
        return await getattr(request.app.state, service).list(limit, offset, actor=actor)

    @router.get(path + "/{id}", tags=[tag], name=f"get_{service}",
                summary="Получить запись", response_model=model, responses=NOT_FOUND)
    async def get_item(request: Request, id: int = Path(gt=0),
                       actor: Actor = Depends(authenticate)):
        return await getattr(request.app.state, service).get(id, actor=actor)

    @router.put(path + "/{id}", tags=[tag], name=f"update_{service}",
                summary=f"Полностью обновить запись ({who})", response_model=model,
                dependencies=write_deps, responses=WRITE_ERRORS)
    async def update_item(body: update_dto, request: Request,
                          id: int = Path(gt=0),
                          actor: Actor = Depends(authenticate)):
        entity = model(**body.model_dump(), id=id)
        return await getattr(request.app.state, service).update(
            entity, id, actor=actor
        )

    @router.delete(path + "/{id}", status_code=204, tags=[tag],
                   name=f"delete_{service}", summary=f"Удалить запись ({who})",
                   dependencies=write_deps, responses=NOT_FOUND)
    async def delete_item(request: Request, id: int = Path(gt=0),
                          actor: Actor = Depends(authenticate)):
        await getattr(request.app.state, service).delete(id, actor=actor)
        return Response(status_code=status.HTTP_204_NO_CONTENT)


def create_entity_router() -> APIRouter:
    router = APIRouter(
        dependencies=[Depends(authenticate)],
        responses={**UNAUTHORIZED, **FORBIDDEN},
    )

    _add_crud(router, path="/goals", tag="goals", service="goal_service",
              model=Goal, create_dto=GoalCreateRequest, update_dto=GoalUpdateRequest)
    # Справочник достижений: читают все, изменяет только admin.
    _add_crud(router, path="/achievements", tag="achievements",
              service="achievement_service", model=Achievement,
              create_dto=AchievementCreateRequest, update_dto=AchievementUpdateRequest,
              admin_write=True)
    _add_crud(router, path="/pomodoro-intervals", tag="pomodoro-intervals",
              service="pomodoro_service", model=PomodoroInterval,
              create_dto=PomodoroIntervalCreateRequest,
              update_dto=PomodoroIntervalUpdateRequest)
    _add_crud(router, path="/study-time-logs", tag="study-time-logs",
              service="time_log_service", model=StudyTimeLog,
              create_dto=StudyTimeLogCreateRequest, update_dto=StudyTimeLogUpdateRequest)
    _add_crud(router, path="/activity-zones", tag="activity-zones",
              service="activity_zone_service", model=ActivityZone,
              create_dto=ActivityZoneCreateRequest, update_dto=ActivityZoneUpdateRequest)
    _add_crud(router, path="/invitations", tag="invitations",
              service="invitation_service", model=Invitation,
              create_dto=InvitationCreateRequest, update_dto=InvitationUpdateRequest)
    _add_crud(router, path="/parent-children", tag="parent-children",
              service="parent_child_service", model=ParentChild,
              create_dto=ParentChildCreateRequest, update_dto=ParentChildUpdateRequest)
    _add_crud(router, path="/user-invite-codes", tag="user-invite-codes",
              service="invite_code_service", model=UserInviteCode,
              create_dto=UserInviteCodeCreateRequest,
              update_dto=UserInviteCodeUpdateRequest)

    @router.get("/study-sessions/{session_id}/pomodoro-intervals",
                tags=["pomodoro-intervals"], summary="Интервалы Pomodoro сессии",
                response_model=list[PomodoroInterval], responses=NOT_FOUND)
    async def list_session_intervals(request: Request, session_id: int = Path(gt=0),
                                     actor: Actor = Depends(authenticate)):
        return await request.app.state.pomodoro_service.list_by_session(
            session_id, actor=actor
        )

    # ---------- user_achievements: составной ключ (user_id, achievement_id) ----------
    # Прогресс по достижениям начисляет система, поэтому изменять его может только admin,
    # а пользователь видит только свой прогресс.
    key = "/user-achievements/{user_id}/{achievement_id}"

    @router.post("/user-achievements", status_code=201, tags=["user-achievements"],
                 summary="Выдать достижение пользователю (только admin)",
                 response_model=UserAchievement, dependencies=[Depends(require_admin)],
                 responses=WRITE_ERRORS)
    async def create_user_achievement(body: UserAchievementCreateRequest,
                                      request: Request,
                                      actor: Actor = Depends(authenticate)):
        return await request.app.state.user_achievement_service.create(
            UserAchievement(**body.model_dump()), actor=actor
        )

    @router.get("/user-achievements", tags=["user-achievements"],
                summary="Список достижений пользователей (свои; admin — все)",
                response_model=list[UserAchievement])
    async def list_user_achievements(request: Request,
                                     limit: int = Query(20, ge=1, le=100),
                                     offset: int = Query(0, ge=0),
                                     actor: Actor = Depends(authenticate)):
        return await request.app.state.user_achievement_service.list(
            limit, offset, actor=actor
        )

    @router.get(key, tags=["user-achievements"], summary="Получить достижение пользователя",
                response_model=UserAchievement, responses=NOT_FOUND)
    async def get_user_achievement(request: Request, user_id: int = Path(gt=0),
                                   achievement_id: int = Path(gt=0),
                                   actor: Actor = Depends(authenticate)):
        return await request.app.state.user_achievement_service.get(
            user_id, achievement_id, actor=actor
        )

    @router.put(key, tags=["user-achievements"],
                summary="Обновить прогресс (только admin)",
                response_model=UserAchievement, dependencies=[Depends(require_admin)],
                responses=WRITE_ERRORS)
    async def update_user_achievement(body: UserAchievementUpdateRequest, request: Request,
                                      user_id: int = Path(gt=0),
                                      achievement_id: int = Path(gt=0),
                                      actor: Actor = Depends(authenticate)):
        entity = UserAchievement(
            user_id=user_id, achievement_id=achievement_id, **body.model_dump()
        )
        return await request.app.state.user_achievement_service.update(
            entity, user_id, achievement_id, actor=actor
        )

    @router.delete(key, status_code=204, tags=["user-achievements"],
                   summary="Отозвать достижение (только admin)",
                   dependencies=[Depends(require_admin)], responses=NOT_FOUND)
    async def delete_user_achievement(request: Request, user_id: int = Path(gt=0),
                                      achievement_id: int = Path(gt=0),
                                      actor: Actor = Depends(authenticate)):
        await request.app.state.user_achievement_service.delete(
            user_id, achievement_id, actor=actor
        )
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router

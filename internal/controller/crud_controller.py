from datetime import datetime

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from pydantic import Field

from internal.controller.auth_dto import UserResponse
from internal.controller.dto import (
    StrictRequest,
    SubjectCreateRequest,
    SubjectResponse,
    SubjectUpdateRequest,
    TaskCreateRequest,
    TaskPatchRequest,
    TaskResponse,
)
from internal.controller.entity_dto import UserCreateRequest, UserUpdateRequest
from internal.controller.errors import (
    ALREADY_EXISTS,
    CONFLICT,
    FORBIDDEN,
    INVALID_INPUT,
    NOT_FOUND,
    UNAUTHORIZED,
)
from internal.controller.security import authenticate, require_admin
from internal.domain import Actor, StudySession, Subject, Task


class StudySessionCreate(StrictRequest):
    user_id: int = Field(gt=0)
    subject_id: int | None = Field(default=None, gt=0)
    goal: str = Field(min_length=1, max_length=500)
    duration_minutes: int = Field(gt=0)
    scheduled_at: datetime


def create_crud_router() -> APIRouter:
    """Защищённые маршруты: без валидного Bearer-токена любой из них вернёт 401.

    Зависимость authenticate навешена на весь роутер, поэтому новый маршрут
    по умолчанию защищён. Операции только для администратора дополнительно
    закрыты require_admin (403 для остальных ролей), а доступ к чужим записям
    проверяют сервисы (403).
    """
    router = APIRouter(
        dependencies=[Depends(authenticate)],
        responses={**UNAUTHORIZED, **FORBIDDEN},
    )

    # ---------- пользователи ----------
    @router.post("/users", status_code=201, tags=["users"],
                 summary="Создать пользователя с любой ролью (только admin)",
                 response_model=UserResponse,
                 dependencies=[Depends(require_admin)],
                 responses={**ALREADY_EXISTS, **INVALID_INPUT})
    async def create_user(body: UserCreateRequest, request: Request,
                          actor: Actor = Depends(authenticate)) -> UserResponse:
        user = await request.app.state.user_service.create(
            **body.model_dump(), actor=actor
        )
        return UserResponse.from_domain(user)

    @router.get("/users", tags=["users"], summary="Список пользователей (только admin)",
                response_model=list[UserResponse],
                dependencies=[Depends(require_admin)])
    async def list_users(request: Request, limit: int = Query(20, ge=1, le=100),
                         offset: int = Query(0, ge=0),
                         actor: Actor = Depends(authenticate)) -> list[UserResponse]:
        users = await request.app.state.user_service.list(limit, offset, actor=actor)
        return [UserResponse.from_domain(user) for user in users]

    @router.get("/users/by-email", tags=["users"],
                summary="Найти пользователя по email (только admin)",
                response_model=UserResponse, dependencies=[Depends(require_admin)],
                responses=NOT_FOUND)
    async def get_user_by_email(email: str, request: Request,
                                actor: Actor = Depends(authenticate)) -> UserResponse:
        user = await request.app.state.user_service.get_by_email(email, actor=actor)
        return UserResponse.from_domain(user)

    @router.get("/users/{user_id}", tags=["users"],
                summary="Получить пользователя (себя или любого — admin)",
                response_model=UserResponse, responses=NOT_FOUND)
    async def get_user(request: Request, user_id: int = Path(gt=0),
                       actor: Actor = Depends(authenticate)) -> UserResponse:
        user = await request.app.state.user_service.get(user_id, actor=actor)
        return UserResponse.from_domain(user)

    @router.put("/users/{user_id}", tags=["users"],
                summary="Обновить профиль (роль меняет только admin)",
                response_model=UserResponse,
                responses={**NOT_FOUND, **ALREADY_EXISTS, **INVALID_INPUT})
    async def update_user(body: UserUpdateRequest, request: Request,
                          user_id: int = Path(gt=0),
                          actor: Actor = Depends(authenticate)) -> UserResponse:
        user = await request.app.state.user_service.update(
            user_id, **body.model_dump(), actor=actor
        )
        return UserResponse.from_domain(user)

    @router.delete("/users/{user_id}", status_code=204, tags=["users"],
                   summary="Удалить пользователя (себя или любого — admin)",
                   responses=NOT_FOUND)
    async def delete_user(request: Request, user_id: int = Path(gt=0),
                          actor: Actor = Depends(authenticate)) -> Response:
        await request.app.state.user_service.delete(user_id, actor=actor)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    # ---------- предметы: полный CRUD через SubjectService ----------
    @router.post("/subjects", status_code=201, tags=["subjects"],
                 summary="Создать предмет", response_model=SubjectResponse,
                 responses={**CONFLICT, **INVALID_INPUT})
    async def create_subject(body: SubjectCreateRequest, request: Request,
                             response: Response,
                             actor: Actor = Depends(authenticate)) -> SubjectResponse:
        subject = await request.app.state.subject_service.create(
            Subject(**body.model_dump()), actor=actor
        )
        response.headers["Location"] = f"/api/v1/subjects/{subject.id}"
        return SubjectResponse.from_domain(subject)

    @router.get("/subjects", tags=["subjects"],
                summary="Список предметов (свои; admin — все)",
                response_model=list[SubjectResponse])
    async def list_subjects(request: Request,
                            limit: int = Query(20, ge=1, le=100),
                            offset: int = Query(0, ge=0),
                            actor: Actor = Depends(authenticate)) -> list[SubjectResponse]:
        items = await request.app.state.subject_service.list(limit, offset, actor=actor)
        return [SubjectResponse.from_domain(item) for item in items]

    @router.get("/subjects/{subject_id}", tags=["subjects"],
                summary="Получить предмет", response_model=SubjectResponse,
                responses=NOT_FOUND)
    async def get_subject(request: Request, subject_id: int = Path(gt=0),
                          actor: Actor = Depends(authenticate)) -> SubjectResponse:
        item = await request.app.state.subject_service.get(subject_id, actor=actor)
        return SubjectResponse.from_domain(item)

    @router.put("/subjects/{subject_id}", tags=["subjects"],
                summary="Полностью обновить предмет",
                response_model=SubjectResponse,
                responses={**NOT_FOUND, **INVALID_INPUT})
    async def update_subject(body: SubjectUpdateRequest, request: Request,
                             subject_id: int = Path(gt=0),
                             actor: Actor = Depends(authenticate)) -> SubjectResponse:
        item = await request.app.state.subject_service.update(
            subject_id, Subject(**body.model_dump()), actor=actor
        )
        return SubjectResponse.from_domain(item)

    @router.delete("/subjects/{subject_id}", status_code=204, tags=["subjects"],
                   summary="Удалить предмет", responses=NOT_FOUND)
    async def delete_subject(request: Request, subject_id: int = Path(gt=0),
                             actor: Actor = Depends(authenticate)) -> Response:
        await request.app.state.subject_service.delete(subject_id, actor=actor)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    # ---------- задачи: создание, чтение и изменение состояния ----------
    @router.post("/tasks", status_code=201, tags=["tasks"],
                 summary="Создать учебную задачу", response_model=TaskResponse,
                 responses={**NOT_FOUND, **CONFLICT, **INVALID_INPUT})
    async def create_task(body: TaskCreateRequest, request: Request,
                          response: Response,
                          actor: Actor = Depends(authenticate)) -> TaskResponse:
        item = await request.app.state.task_service.create(
            Task(**body.model_dump()), actor=actor
        )
        response.headers["Location"] = f"/api/v1/tasks/{item.id}"
        return TaskResponse.from_domain(item)

    @router.get("/tasks", tags=["tasks"], summary="Список задач (свои; admin — все)",
                response_model=list[TaskResponse])
    async def list_tasks(request: Request,
                         limit: int = Query(20, ge=1, le=100),
                         offset: int = Query(0, ge=0),
                         actor: Actor = Depends(authenticate)) -> list[TaskResponse]:
        items = await request.app.state.task_service.list(limit, offset, actor=actor)
        return [TaskResponse.from_domain(item) for item in items]

    @router.get("/tasks/{task_id}", tags=["tasks"], summary="Получить задачу",
                response_model=TaskResponse, responses=NOT_FOUND)
    async def get_task(request: Request, task_id: int = Path(gt=0),
                       actor: Actor = Depends(authenticate)) -> TaskResponse:
        item = await request.app.state.task_service.get(task_id, actor=actor)
        return TaskResponse.from_domain(item)

    @router.patch("/tasks/{task_id}", tags=["tasks"],
                  summary="Изменить задачу или отметить выполненной",
                  response_model=TaskResponse,
                  responses={**NOT_FOUND, **CONFLICT, **INVALID_INPUT})
    async def patch_task(body: TaskPatchRequest, request: Request,
                         task_id: int = Path(gt=0),
                         actor: Actor = Depends(authenticate)) -> TaskResponse:
        changes = body.model_dump(exclude_unset=True)
        item = await request.app.state.task_service.patch(task_id, changes, actor=actor)
        return TaskResponse.from_domain(item)

    @router.delete("/tasks/{task_id}", status_code=204, tags=["tasks"],
                   summary="Удалить задачу", responses=NOT_FOUND)
    async def delete_task(request: Request, task_id: int = Path(gt=0),
                          actor: Actor = Depends(authenticate)) -> Response:
        await request.app.state.task_service.delete(task_id, actor=actor)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    # ---------- учебные сессии ----------
    @router.post("/study-sessions", status_code=201, tags=["study-sessions"],
                 summary="Запланировать учебную сессию (транзакция)",
                 description="В одной транзакции блокирует пользователя (FOR UPDATE), "
                             "проверяет пересечение по времени и создаёт сессию.",
                 responses={**NOT_FOUND, **CONFLICT, **INVALID_INPUT})
    async def schedule_session(body: StudySessionCreate, request: Request,
                               actor: Actor = Depends(authenticate)) -> StudySession:
        session = StudySession(**body.model_dump())
        return await request.app.state.study_session_service.schedule(session, actor=actor)

    @router.get("/study-sessions", tags=["study-sessions"],
                summary="Список учебных сессий (свои; admin — все)")
    async def list_sessions(request: Request, limit: int = Query(20, ge=1, le=100),
                            offset: int = Query(0, ge=0),
                            actor: Actor = Depends(authenticate)) -> list[StudySession]:
        return await request.app.state.study_session_service.list(limit, offset, actor=actor)

    @router.get("/study-sessions/{session_id}", tags=["study-sessions"],
                summary="Получить учебную сессию", responses=NOT_FOUND)
    async def get_session(request: Request, session_id: int = Path(gt=0),
                          actor: Actor = Depends(authenticate)) -> StudySession:
        return await request.app.state.study_session_service.get(session_id, actor=actor)

    @router.delete("/study-sessions/{session_id}", status_code=204, tags=["study-sessions"],
                   summary="Удалить учебную сессию", responses=NOT_FOUND)
    async def delete_session(request: Request, session_id: int = Path(gt=0),
                             actor: Actor = Depends(authenticate)) -> Response:
        await request.app.state.study_session_service.delete(session_id, actor=actor)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router

import logging
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from internal.auth import BcryptPasswordHasher, JwtProvider
from internal.config.settings import load_config
from internal.controller.access_log import register_access_log
from internal.controller.auth_controller import create_auth_router
from internal.controller.crud_controller import create_crud_router
from internal.controller.entity_controller import create_entity_router
from internal.controller.errors import register_error_handlers
from internal.controller.health_controller import create_health_router
from internal.database.postgres import create_pool_with_retries
from internal.repository.postgres import (
    PostgresAchievementRepository,
    PostgresActivityZoneRepository,
    PostgresGoalRepository,
    PostgresInvitationRepository,
    PostgresParentChildRepository,
    PostgresPomodoroIntervalRepository,
    PostgresStudySessionRepository,
    PostgresStudyTimeLogRepository,
    PostgresSubjectRepository,
    PostgresTaskRepository,
    PostgresUserAchievementRepository,
    PostgresUserInviteCodeRepository,
    PostgresUserRepository,
)
from internal.service.auth_service import AuthService
from internal.service.entity_services import build_entity_services
from internal.service.health_service import HealthService
from internal.service.study_session_service import StudySessionService
from internal.service.subject_service import SubjectService
from internal.service.task_service import TaskService
from internal.service.user_service import UserService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(requestId)s] %(name)s: %(message)s",
)
config = load_config()
health_service = HealthService(config)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Приложение начнёт обслуживать запросы после подключения к БД.
    pool = await create_pool_with_retries(config)
    app.state.db_pool = pool

    # Репозитории получают пул соединений из ЛР 5 и передаются в слой сервисов.
    app.state.user_repo = PostgresUserRepository(pool)
    app.state.subject_repo = PostgresSubjectRepository(pool)
    app.state.task_repo = PostgresTaskRepository(pool)
    app.state.study_session_repo = PostgresStudySessionRepository(pool)
    app.state.study_session_service = StudySessionService(pool)

    # Service Layer: контроллеры получают сервисы, а сервисы — репозитории.
    app.state.subject_service = SubjectService(app.state.subject_repo)
    app.state.task_service = TaskService(
        app.state.task_repo,
        app.state.subject_repo,
    )

    # Аутентификация: bcrypt для паролей и JWT, секрет и TTL берутся из окружения.
    hasher = BcryptPasswordHasher()
    app.state.jwt = JwtProvider(config.jwt_secret, config.jwt_ttl_seconds)
    app.state.auth_service = AuthService(app.state.user_repo, hasher, app.state.jwt)
    app.state.user_service = UserService(app.state.user_repo, hasher)

    # Остальные сущности БД: цели, достижения, интервалы, логи, зоны, приглашения и т.д.
    entities = build_entity_services(
        subjects=app.state.subject_repo,
        sessions=app.state.study_session_repo,
        goals=PostgresGoalRepository(pool),
        achievements=PostgresAchievementRepository(pool),
        intervals=PostgresPomodoroIntervalRepository(pool),
        time_logs=PostgresStudyTimeLogRepository(pool),
        zones=PostgresActivityZoneRepository(pool),
        invitations=PostgresInvitationRepository(pool),
        parent_children=PostgresParentChildRepository(pool),
        user_achievements=PostgresUserAchievementRepository(pool),
        invite_codes=PostgresUserInviteCodeRepository(pool),
    )
    app.state.goal_service = entities.goals
    app.state.achievement_service = entities.achievements
    app.state.pomodoro_service = entities.pomodoro_intervals
    app.state.time_log_service = entities.study_time_logs
    app.state.activity_zone_service = entities.activity_zones
    app.state.invitation_service = entities.invitations
    app.state.parent_child_service = entities.parent_children
    app.state.user_achievement_service = entities.user_achievements
    app.state.invite_code_service = entities.user_invite_codes
    try:
        yield
    finally:
        await app.state.db_pool.close()


app = FastAPI(title=config.app_name, version=config.app_version, lifespan=lifespan)
# Публичные маршруты: /health, /auth/register, /auth/login.
app.include_router(create_health_router(health_service), prefix="/api/v1")
app.include_router(create_auth_router(), prefix="/api/v1")
# Все остальные маршруты требуют Bearer-токен (authenticate навешен внутри роутеров).
app.include_router(create_crud_router(), prefix="/api/v1")
app.include_router(create_entity_router(), prefix="/api/v1")
# Минимальный фронтенд (web/site.html) на «/» и тестовая панель API (web/index.html) на «/ui».
# Тот же origin, поэтому CORS не нужен. В OpenAPI эти страницы не попадают.
WEB_DIR = Path(__file__).resolve().parents[2] / "web"


def _page(name: str) -> HTMLResponse:
    file = WEB_DIR / name
    if not file.is_file():
        return HTMLResponse("page not found", status_code=404)
    return HTMLResponse(file.read_text(encoding="utf-8"))


@app.get("/", include_in_schema=False, response_class=HTMLResponse)
async def site() -> HTMLResponse:
    return _page("site.html")


@app.get("/ui", include_in_schema=False, response_class=HTMLResponse)
async def ui() -> HTMLResponse:
    return _page("index.html")


# Порядок важен: access log регистрируется первым, т.е. оказывается внутри
# middleware с X-Request-ID и пишет в журнал тот же requestId.
register_access_log(app)
register_error_handlers(app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("cmd.app.main:app", host="0.0.0.0", port=config.http_port, reload=True,
                access_log=False)

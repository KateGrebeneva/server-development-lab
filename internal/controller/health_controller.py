import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from internal.service.health_service import HealthService

logger = logging.getLogger("studly.api")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _down() -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"status": "DOWN", "db": "DOWN", "timestamp": _now()},
    )


def create_health_router(health_service: HealthService) -> APIRouter:
    router = APIRouter()

    @router.get("/health", tags=["health"], summary="Проверка работоспособности и БД")
    async def health(request: Request):
        pool = getattr(request.app.state, "db_pool", None)
        if pool is None:
            return _down()

        try:
            info = await health_service.get_health(pool)
        except Exception as exc:
            # В лог попадает только тип ошибки: текст может содержать параметры подключения.
            logger.warning("health check: database is unavailable (%s)", type(exc).__name__)
            return _down()

        return {
            "status": info.status,
            "db": "UP",
            "timestamp": _now(),
            "app_name": info.app_name,
            "version": info.version,
            "environment": info.environment,
            "uptime": info.uptime,
        }

    return router

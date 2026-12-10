import asyncio
from dataclasses import dataclass
from time import monotonic

import asyncpg

from internal.config.settings import Config

DB_CHECK_TIMEOUT_SECONDS = 2.0


@dataclass(frozen=True)
class HealthInfo:
    status: str
    app_name: str
    version: str
    environment: str
    uptime: float


class HealthService:
    def __init__(self, config: Config, db_timeout: float = DB_CHECK_TIMEOUT_SECONDS) -> None:
        self._config = config
        self._db_timeout = db_timeout
        self._started_at = monotonic()

    async def get_health(self, pool: asyncpg.Pool) -> HealthInfo:
        """Проверяет именно доступность БД (SELECT 1), а не только работу HTTP-сервера.

        Проверка ограничена по времени: если PostgreSQL «завис» или недоступен,
        метод бросает исключение (TimeoutError / ошибку asyncpg), а контроллер вернёт 503.
        """
        await asyncio.wait_for(self._ping(pool), timeout=self._db_timeout)
        return HealthInfo(
            status="UP",
            app_name=self._config.app_name,
            version=self._config.app_version,
            environment=self._config.app_env,
            uptime=round(monotonic() - self._started_at, 3),
        )

    @staticmethod
    async def _ping(pool: asyncpg.Pool) -> None:
        async with pool.acquire() as connection:
            await connection.fetchval("SELECT 1")

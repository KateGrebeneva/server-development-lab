"""Структурированный журнал HTTP-запросов (access log).

Одна запись на запрос, одна строка JSON:
  {"ts": "...", "event": "http_request", "requestId": "...", "method": "GET",
   "path": "/api/v1/tasks", "status": 200, "latency_ms": 3.2, "userId": 7}

В журнал НЕ попадают заголовки (Authorization, Cookie), тело запроса (пароли),
строка запроса (?email=...) и сам JWT: эти данные middleware просто не читает.

Порядок подключения: register_access_log() вызывается ДО register_error_handlers(),
тогда журналирование оказывается внутри middleware с X-Request-ID и видит requestId.
"""
import json
import logging
import sys
import time
from datetime import datetime, timezone

from fastapi import FastAPI

from internal.controller.errors import request_id_var

access_logger = logging.getLogger("studly.access")


def _configure_logger() -> None:
    if not any(getattr(h, "_studly_access", False) for h in access_logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        handler._studly_access = True  # type: ignore[attr-defined]
        access_logger.addHandler(handler)
    access_logger.setLevel(logging.INFO)
    access_logger.propagate = False  # чистый JSON, без префикса корневого логгера


class AccessLogMiddleware:
    """Чистый ASGI-middleware: не читает ни тело, ни заголовки запроса."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_holder = {"status": 500}

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            self._log(scope, status_holder["status"], started)

    @staticmethod
    def _log(scope, status: int, started: float) -> None:
        actor = scope.get("state", {}).get("actor")  # кладёт authenticate()
        record = {
            "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "event": "http_request",
            "requestId": request_id_var.get(),
            "method": scope.get("method"),
            "path": scope.get("path"),
            "status": status,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "userId": getattr(actor, "user_id", None),
        }
        level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        access_logger.log(level, json.dumps(record, ensure_ascii=False))


def register_access_log(app: FastAPI) -> None:
    _configure_logger()
    app.add_middleware(AccessLogMiddleware)

"""Ф1: GET /api/v1/health проверяет БД и возвращает 200 UP / 503 DOWN."""
import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from internal.config.settings import Config
from internal.controller.health_controller import create_health_router
from internal.service.health_service import HealthService

CONFIG = Config(
    app_name="Studly API", app_env="test", http_port=8080, app_version="1.0.0",
    db_host="x", db_port=5432, db_user="u", db_password="p", db_name="n",
    db_max_conns=1, jwt_secret="s" * 32, jwt_ttl_seconds=60,
)


class _Acquire:
    def __init__(self, conn=None, error=None, delay=0.0):
        self._conn, self._error, self._delay = conn, error, delay

    async def __aenter__(self):
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._error:
            raise self._error
        return self._conn

    async def __aexit__(self, *exc):
        return False


class FakeConnection:
    def __init__(self):
        self.queries = []

    async def fetchval(self, query, *args):
        self.queries.append(query)
        return 1


class FakePool:
    def __init__(self, conn=None, error=None, delay=0.0):
        self._args = (conn, error, delay)

    def acquire(self):
        return _Acquire(*self._args)


def make_client(pool, timeout=0.2):
    app = FastAPI()
    app.state.db_pool = pool
    app.include_router(create_health_router(HealthService(CONFIG, db_timeout=timeout)),
                       prefix="/api/v1")
    return TestClient(app)


def test_health_is_up_and_runs_select_1():
    conn = FakeConnection()
    response = make_client(FakePool(conn=conn)).get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "UP" and body["db"] == "UP"
    assert "timestamp" in body
    assert conn.queries == ["SELECT 1"]


def test_health_is_503_when_database_refuses_connection():
    pool = FakePool(error=ConnectionRefusedError("db is down"))
    response = make_client(pool).get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "DOWN" and body["db"] == "DOWN"
    assert "db is down" not in response.text  # детали ошибки наружу не отдаются


def test_health_is_503_when_database_hangs():
    pool = FakePool(conn=FakeConnection(), delay=2.0)
    response = make_client(pool, timeout=0.05).get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["db"] == "DOWN"


def test_health_is_503_when_pool_is_not_created():
    response = make_client(None).get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "DOWN"

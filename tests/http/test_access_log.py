"""Ф2: структурированный access log без утечки паролей и токенов."""
import json
import logging

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from internal.controller.access_log import access_logger, register_access_log
from internal.controller.errors import register_error_handlers
from internal.domain import Actor

SECRET_TOKEN = "eyJhbGciOiJIUzI1NiJ9.SUPER-SECRET-TOKEN.signature"
SECRET_PASSWORD = "hunter2-very-secret"


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(record.getMessage())


@pytest.fixture
def logs():
    handler = ListHandler()
    access_logger.addHandler(handler)
    yield handler
    access_logger.removeHandler(handler)


@pytest.fixture
def client(logs):
    app = FastAPI()
    register_access_log(app)        # сначала access log,
    register_error_handlers(app)    # затем middleware с X-Request-ID

    @app.get("/ping")
    async def ping():
        return {"ok": True}

    @app.post("/login")
    async def login(request: Request):
        await request.json()
        return {"accessToken": SECRET_TOKEN}

    @app.get("/secure")
    async def secure(request: Request):
        request.state.actor = Actor(user_id=42, role="student")  # как делает authenticate()
        return {"ok": True}

    @app.get("/boom")
    async def boom():
        raise RuntimeError("boom")

    return TestClient(app, raise_server_exceptions=False)


def records(logs):
    return [json.loads(line) for line in logs.lines]


def test_each_request_produces_one_json_record_with_required_fields(client, logs):
    response = client.get("/ping")
    [record] = records(logs)
    assert record["event"] == "http_request"
    assert record["method"] == "GET"
    assert record["path"] == "/ping"
    assert record["status"] == 200
    assert isinstance(record["latency_ms"], (int, float)) and record["latency_ms"] >= 0
    assert record["userId"] is None
    # requestId в журнале совпадает с заголовком ответа
    assert record["requestId"] == response.headers["X-Request-ID"] != "-"


def test_user_id_is_logged_for_authorized_request(client, logs):
    client.get("/secure")
    assert records(logs)[0]["userId"] == 42


def test_error_statuses_are_logged(client, logs):
    assert client.get("/missing").status_code == 404
    assert client.get("/boom").status_code == 500
    assert [r["status"] for r in records(logs)] == [404, 500]


def test_secrets_never_reach_the_log(client, logs):
    client.post(
        "/login?email=student@example.com&password=" + SECRET_PASSWORD,
        json={"email": "student@example.com", "password": SECRET_PASSWORD},
        headers={"Authorization": f"Bearer {SECRET_TOKEN}"},
    )
    text = "\n".join(logs.lines)
    assert text
    for secret in (SECRET_PASSWORD, SECRET_TOKEN, "Bearer", "Authorization",
                   "student@example.com", "password"):
        assert secret not in text, secret
    assert records(logs)[0]["path"] == "/login"  # без query string

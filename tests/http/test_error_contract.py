import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import Field
from internal.controller.dto import StrictRequest
from internal.controller.errors import register_error_handlers
from internal.domain import ErrNotFound

class ItemRequest(StrictRequest):
    name: str = Field(min_length=2, max_length=20)
    count: int = Field(ge=1, le=10)

def make_app():
    app = FastAPI()
    register_error_handlers(app)

    @app.post("/items")
    async def create_item(body: ItemRequest):
        return body

    @app.get("/items")
    async def list_items(limit: int = Query(20, ge=1, le=100)):
        return {"limit": limit}

    @app.get("/missing")
    async def missing():
        raise ErrNotFound("item not found")

    @app.get("/boom")
    async def boom():
        raise RuntimeError("secret database relation details")

    return app

@pytest.fixture
def client():
    return TestClient(make_app(), raise_server_exceptions=False)

def test_validation_error_contains_field_and_request_id(client):
    response = client.post("/items", json={"name": "", "count": 0})
    assert response.status_code == 400
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert {item["field"] for item in body["details"]} >= {"name", "count"}
    assert response.headers["X-Request-ID"] == body["requestId"]

def test_not_found_uses_common_format(client):
    response = client.get("/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert response.headers["X-Request-ID"] == response.json()["error"]["requestId"]

def test_internal_error_does_not_leak_details(client):
    response = client.get("/boom")
    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "INTERNAL_ERROR"
    assert body["message"] == "internal server error"
    assert "secret database" not in response.text
    assert body["requestId"] == response.headers["X-Request-ID"]

def test_unknown_json_field_is_rejected(client):
    response = client.post("/items", json={"name": "Math", "count": 2, "role": "admin"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "MALFORMED_JSON"

def test_limit_range_is_validated(client):
    response = client.get("/items?limit=1000")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_malformed_json_is_rejected(client):
    response = client.post(
        "/items",
        content='{"name":',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "MALFORMED_JSON"

"""Ф6: openapi.yaml синхронизирован с реальными маршрутами приложения."""
import re
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from fastapi.routing import APIRoute

from internal.config.settings import Config
from internal.controller.auth_controller import create_auth_router
from internal.controller.crud_controller import create_crud_router
from internal.controller.entity_controller import create_entity_router
from internal.controller.health_controller import create_health_router
from internal.service.health_service import HealthService

SPEC = yaml.safe_load((Path(__file__).parents[2] / "openapi.yaml").read_text(encoding="utf-8"))
METHODS = {"get", "post", "put", "patch", "delete"}
CONFIG = Config(
    app_name="t", app_env="t", http_port=1, app_version="1", db_host="h", db_port=1,
    db_user="u", db_password="p", db_name="n", db_max_conns=1, jwt_secret="s" * 32,
    jwt_ttl_seconds=1,
)


def norm(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


@pytest.fixture(scope="module")
def code_routes() -> set[tuple[str, str]]:
    app = FastAPI()
    for router in (create_health_router(HealthService(CONFIG)), create_auth_router(),
                   create_crud_router(), create_entity_router()):
        app.include_router(router, prefix="/api/v1")
    return {
        (method.lower(), norm(route.path.removeprefix("/api/v1")))
        for route in app.routes if isinstance(route, APIRoute)
        for method in route.methods
    }


def test_every_route_is_documented_and_nothing_extra(code_routes):
    spec_routes = {(m, norm(p)) for p, ops in SPEC["paths"].items() for m in ops if m in METHODS}
    assert code_routes - spec_routes == set(), "есть в коде, нет в openapi.yaml"
    assert spec_routes - code_routes == set(), "есть в openapi.yaml, нет в коде"


def test_security_scheme_and_public_endpoints():
    assert SPEC["components"]["securitySchemes"]["bearerAuth"]["scheme"] == "bearer"
    assert SPEC["security"] == [{"bearerAuth": []}]
    public = {(m, p) for p, ops in SPEC["paths"].items() for m, o in ops.items() if o.get("security") == []}
    assert public == {("get", "/health"), ("post", "/auth/register"), ("post", "/auth/login")}


def test_common_error_schema_and_all_error_codes_are_described():
    assert "Error" in SPEC["components"]["schemas"]
    used = {code for ops in SPEC["paths"].values() for o in ops.values() for code in o["responses"]}
    assert {"400", "401", "403", "404", "409", "500"} <= used


def test_all_refs_resolve():
    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                target = SPEC
                for key in node["$ref"].removeprefix("#/").split("/"):
                    target = target[key]
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(SPEC)

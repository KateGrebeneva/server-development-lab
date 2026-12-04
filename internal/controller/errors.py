import logging
import uuid
from datetime import datetime, timezone
from contextvars import ContextVar
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from internal.domain import (
    DomainError,
    ErrAlreadyExists,
    ErrConflict,
    ErrForbidden,
    ErrInvalidInput,
    ErrNotFound,
    ErrUnauthorized,
)

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
_old_record_factory = logging.getLogRecordFactory()

def _record_factory(*args, **kwargs):
    record = _old_record_factory(*args, **kwargs)
    record.requestId = request_id_var.get()
    return record

logging.setLogRecordFactory(_record_factory)
logger = logging.getLogger("studly.api")

class FieldIssue(BaseModel):
    field: str
    issue: str

class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[FieldIssue] = []
    requestId: str
    timestamp: str

class ErrorResponse(BaseModel):
    error: ErrorBody

NOT_FOUND = {404: {"model": ErrorResponse, "description": "Ресурс не найден"}}
ALREADY_EXISTS = {409: {"model": ErrorResponse, "description": "Нарушение уникальности"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Конфликт состояния или связи"}}
INVALID_INPUT = {400: {"model": ErrorResponse, "description": "Неверные входные данные"}}
UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Токен отсутствует, неверен или просрочен"}}
FORBIDDEN = {403: {"model": ErrorResponse, "description": "Недостаточно прав или чужой ресурс"}}

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

def _payload(code: str, message: str, request_id: str, details: list[dict[str, str]] | None = None):
    error: dict[str, Any] = {
        "code": code, "message": message, "requestId": request_id,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    if details:
        error["details"] = details
    return {"error": error}

def register_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        rid = str(uuid.uuid4())
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = rid
            return response
        except Exception:
            logger.exception("Unhandled request error requestId=%s", rid)
            response = JSONResponse(status_code=500, content=_payload(
                "INTERNAL_ERROR", "internal server error", rid))
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            request_id_var.reset(token)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        issues = []
        malformed = False
        for err in exc.errors():
            loc = err.get("loc", ())
            field = str(loc[-1]) if loc else "body"
            typ = err.get("type", "")
            if typ in {"json_invalid", "extra_forbidden", "int_parsing", "float_parsing", "bool_parsing", "string_type"} and (typ != "string_type" or "body" in loc):
                malformed = True
            issues.append({"field": field, "issue": "unknown field" if typ == "extra_forbidden"
                           else err.get("msg", "invalid value")})
        rid = request_id_var.get()
        code = "MALFORMED_JSON" if malformed else "VALIDATION_ERROR"
        message = ("request body is not valid JSON for this operation" if malformed
                   else "request validation failed")
        return JSONResponse(status_code=400, content=_payload(code, message, rid, issues))

    @app.exception_handler(DomainError)
    async def domain_handler(request: Request, exc: DomainError):
        rid = request_id_var.get()
        headers = None
        if isinstance(exc, ErrUnauthorized):
            status, code = 401, "UNAUTHORIZED"
            headers = {"WWW-Authenticate": "Bearer"}
        elif isinstance(exc, ErrForbidden):
            status, code = 403, "FORBIDDEN"
        elif isinstance(exc, ErrNotFound):
            status, code = 404, "NOT_FOUND"
        elif isinstance(exc, (ErrConflict, ErrAlreadyExists)):
            status, code = 409, "CONFLICT"
        elif isinstance(exc, ErrInvalidInput):
            status, code = 400, "INVALID_INPUT"
        else:
            status, code = 500, "INTERNAL_ERROR"
        if status == 500:
            logger.exception("Unhandled domain error requestId=%s", rid, exc_info=exc)
            message = "internal server error"
        else:
            message = str(exc)
        return JSONResponse(
            status_code=status, content=_payload(code, message, rid), headers=headers
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        rid = request_id_var.get()
        status = exc.status_code
        code = {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            415: "UNSUPPORTED_MEDIA_TYPE",
        }.get(status, f"HTTP_{status}")
        message = "resource not found" if status == 404 else str(exc.detail)
        return JSONResponse(status_code=status, content=_payload(code, message, rid))

    @app.exception_handler(Exception)
    async def unexpected_handler(request: Request, exc: Exception):
        rid = request_id_var.get()
        logger.exception("Unhandled error requestId=%s", rid, exc_info=exc)
        return JSONResponse(status_code=500, content=_payload("INTERNAL_ERROR", "internal server error", rid))

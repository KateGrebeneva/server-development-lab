from fastapi import APIRouter, Request

from internal.controller.auth_dto import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from internal.controller.errors import ALREADY_EXISTS, INVALID_INPUT, UNAUTHORIZED


def create_auth_router() -> APIRouter:
    router = APIRouter(prefix="/auth", tags=["auth"])

    @router.post("/register", status_code=201, summary="Регистрация пользователя",
                 response_model=UserResponse,
                 responses={**ALREADY_EXISTS, **INVALID_INPUT})
    async def register(body: RegisterRequest, request: Request) -> UserResponse:
        user = await request.app.state.auth_service.register(
            email=body.email, password=body.password, name=body.name, role=body.role
        )
        return UserResponse.from_domain(user)

    @router.post("/login", summary="Вход и получение JWT",
                 response_model=AuthResponse,
                 responses={**UNAUTHORIZED, **INVALID_INPUT})
    async def login(body: LoginRequest, request: Request) -> AuthResponse:
        result = await request.app.state.auth_service.login(
            email=body.email, password=body.password
        )
        return AuthResponse(
            accessToken=result.access_token,
            tokenType=result.token_type,
            expiresIn=result.expires_in,
        )

    return router

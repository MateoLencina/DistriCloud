"""Punto de entrada de FastAPI con manejo centralizado de errores de Dominio y CORS."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.router import api_v1_router
from app.application.services.auth_service import AuthService
from app.core.config import get_settings
from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.repositories.sqlalchemy_user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from app.infrastructure.security.jwt_token_provider import JwtTokenProvider


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    """Inicializa de forma segura e idempotente el primer usuario ADMIN si está configurado."""
    settings = get_settings()
    if settings.initial_admin_email and settings.initial_admin_password:
        session = SessionLocal()
        try:
            service = AuthService(
                user_repo=SqlAlchemyUserRepository(session),
                password_hasher=Argon2PasswordHasher(),
                token_provider=JwtTokenProvider(
                    secret_key=settings.jwt_secret_key,
                    algorithm=settings.jwt_algorithm,
                    expire_minutes=settings.jwt_expire_minutes,
                ),
            )
            service.ensure_initial_admin(
                email=settings.initial_admin_email,
                password=settings.initial_admin_password,
                full_name=settings.initial_admin_name,
            )
        except SQLAlchemyError:
            session.rollback()
        finally:
            session.close()
    yield


def create_app() -> FastAPI:
    """Factory de la aplicación FastAPI (facilita pruebas de integración limpias)."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        description=(
            "API REST para DistriCloud ERP — Gestión Cloud de Compras, "
            "Ventas, Stock, Cajas e Informes."
        ),
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(AuthenticationError)
    async def handle_authentication_error(
        _request: Request, exc: AuthenticationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
            content={"detail": str(exc), "error_type": exc.__class__.__name__},
        )

    @application.exception_handler(AuthorizationError)
    async def handle_authorization_error(
        _request: Request, exc: AuthorizationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=403,
            content={"detail": str(exc), "error_type": exc.__class__.__name__},
        )

    @application.exception_handler(NotFoundError)
    async def handle_not_found_error(_request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": str(exc), "error_type": exc.__class__.__name__},
        )

    @application.exception_handler(DuplicateEntityError)
    async def handle_duplicate_entity_error(
        _request: Request, exc: DuplicateEntityError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc), "error_type": exc.__class__.__name__},
        )

    @application.exception_handler(BusinessRuleViolationError)
    async def handle_business_rule_violation(
        _request: Request, exc: BusinessRuleViolationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": str(exc), "error_type": exc.__class__.__name__},
        )

    application.include_router(api_v1_router)
    return application


app = create_app()

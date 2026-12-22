"""Punto de entrada de FastAPI con manejo centralizado de errores de Dominio y CORS."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.domain.exceptions import BusinessRuleViolationError


def create_app() -> FastAPI:
    """Factory de la aplicación FastAPI (facilita pruebas de integración limpias)."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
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

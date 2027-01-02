"""Enrutador principal de la versión 1 de la API REST."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    accounts,
    auth,
    cash,
    catalog,
    commercial,
    fiscal,
    health,
    logistics,
    promotions,
    purchases,
    reports,
    sales,
    settings,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(settings.router)
api_v1_router.include_router(fiscal.router)
api_v1_router.include_router(catalog.router)
api_v1_router.include_router(promotions.router)
api_v1_router.include_router(cash.router)
api_v1_router.include_router(purchases.router)
api_v1_router.include_router(sales.router)
api_v1_router.include_router(commercial.router)
api_v1_router.include_router(logistics.router)
api_v1_router.include_router(accounts.router)
api_v1_router.include_router(reports.router)

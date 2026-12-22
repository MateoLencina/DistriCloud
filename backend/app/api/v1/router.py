"""Enrutador principal de la versión 1 de la API REST."""

from fastapi import APIRouter

from app.api.v1.endpoints import health

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)

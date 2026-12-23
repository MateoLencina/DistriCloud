"""Pruebas unitarias de configuración de entorno cloud (CORS y URLs PostgreSQL)."""

import pytest

from app.core.config import Settings


def test_cors_origins_parses_comma_separated_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:4200, https://districloud.vercel.app")
    settings = Settings(_env_file=None)
    assert settings.cors_origins == [
        "http://localhost:4200",
        "https://districloud.vercel.app",
    ]


def test_normalized_database_url_converts_cloud_postgres_schemes() -> None:
    s1 = Settings(_env_file=None, database_url="postgres://user:pass@host/db")
    s2 = Settings(_env_file=None, database_url="postgresql://user:pass@host/db")
    assert s1.normalized_database_url == "postgresql+psycopg://user:pass@host/db"
    assert s2.normalized_database_url == "postgresql+psycopg://user:pass@host/db"

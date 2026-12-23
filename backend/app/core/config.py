"""Configuración centralizada y tipada de la aplicación (12-Factor App)."""

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Variables de configuración leídas desde entorno o archivo .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local", "../.env", "../.env.local"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "DistriCloud API"
    app_version: str = "0.1.0"
    environment: str = "development"
    database_url: str = "sqlite:///./districloud_dev.db"

    jwt_secret_key: str = "dev-only-secret-key-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    initial_admin_email: str = ""
    initial_admin_password: str = ""
    initial_admin_name: str = "Administrador DistriCloud"

    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:4200"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def normalized_database_url(self) -> str:
        """Normaliza URLs de proveedores cloud (postgres:// -> postgresql+psycopg://)."""
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    """Devuelve la instancia cacheada de configuración."""
    return Settings()

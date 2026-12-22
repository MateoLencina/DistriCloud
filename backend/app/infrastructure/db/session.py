"""Configuración del motor SQLAlchemy 2.0 y generador de sesiones transaccionales."""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

connect_args = (
    {"check_same_thread": False} if settings.normalized_database_url.startswith("sqlite") else {}
)

engine = create_engine(
    settings.normalized_database_url,
    pool_pre_ping=True,
    connect_args=connect_args,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db_session() -> Generator[Session]:
    """Dependencia FastAPI que entrega una sesión de base de datos por petición HTTP."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()

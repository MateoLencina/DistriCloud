"""Entorno de migraciones Alembic conectado a Settings y SQLAlchemy 2.0."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import app.infrastructure.db.models  # noqa: F401
from app.core.config import get_settings
from app.infrastructure.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Ejecuta migraciones generando SQL sin abrir conexión activa."""
    url = get_settings().normalized_database_url
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Ejecuta migraciones directamente sobre el motor PostgreSQL/SQLite configurado."""
    url = get_settings().normalized_database_url
    connectable = create_engine(url, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

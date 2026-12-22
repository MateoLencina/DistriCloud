"""Clase base declarativa para los modelos ORM de SQLAlchemy 2.0."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base común para todas las tablas persistidas en PostgreSQL."""

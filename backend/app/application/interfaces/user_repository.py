"""Contrato de persistencia para la entidad User (Patrón Repository)."""

from typing import Protocol
from uuid import UUID

from app.domain.entities.user import User


class UserRepository(Protocol):
    """Abstrae el acceso a datos de usuarios respecto del motor SQL."""

    def get_by_id(self, user_id: UUID) -> User | None: ...

    def get_by_email(self, email: str) -> User | None: ...

    def list_all(self) -> list[User]: ...

    def count_all(self) -> int: ...

    def save(self, user: User) -> User: ...

"""Contratos (Interfaces) de seguridad para inversión de dependencias (SOLID - DIP)."""

from typing import Protocol
from uuid import UUID

from app.application.dtos.auth_dto import TokenPayloadDto
from app.domain.enums import UserRole


class PasswordHasher(Protocol):
    """Contrato para hashear y verificar contraseñas sin acoplar el algoritmo."""

    def hash(self, plain_password: str) -> str: ...

    def verify(self, plain_password: str, password_hash: str) -> bool: ...


class TokenProvider(Protocol):
    """Contrato para emitir y decodificar tokens de acceso."""

    def create_access_token(self, user_id: UUID, role: UserRole) -> str: ...

    def decode_access_token(self, token: str) -> TokenPayloadDto: ...

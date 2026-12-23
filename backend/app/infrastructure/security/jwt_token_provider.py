"""Implementación de emisión y validación de JSON Web Tokens (JWT)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pydantic import ValidationError

from app.application.dtos.auth_dto import TokenPayloadDto
from app.domain.enums import UserRole
from app.domain.exceptions import AuthenticationError


class JwtTokenProvider:
    """Emite y valida tokens JWT firmados con HMAC-SHA256."""

    def __init__(
        self,
        secret_key: str,
        algorithm: str = "HS256",
        expire_minutes: int = 480,
    ) -> None:
        self._secret_key = secret_key
        self._algorithm = algorithm
        self._expire_minutes = expire_minutes

    def create_access_token(self, user_id: UUID, role: UserRole) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": str(user_id),
            "role": role.value,
            "iat": now,
            "exp": now + timedelta(minutes=self._expire_minutes),
        }
        return jwt.encode(payload, self._secret_key, algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> TokenPayloadDto:
        try:
            decoded = jwt.decode(
                token,
                self._secret_key,
                algorithms=[self._algorithm],
            )
            return TokenPayloadDto(sub=UUID(decoded["sub"]), role=UserRole(decoded["role"]))
        except (jwt.PyJWTError, KeyError, ValueError, ValidationError) as exc:
            raise AuthenticationError("Token de sesión inválido o expirado.") from exc

"""DTOs (Data Transfer Objects) de entrada y salida para Autenticación y Usuarios."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.user import User
from app.domain.enums import UserRole


class LoginRequestDto(BaseModel):
    """Credenciales enviadas al iniciar sesión."""

    email: str
    password: str


class CreateUserRequestDto(BaseModel):
    """Datos para registrar un nuevo integrante del negocio."""

    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.PARTNER


class UpdateOwnProfileDto(BaseModel):
    """Edición del propio nombre desde Mi Perfil."""

    full_name: str = Field(min_length=2, max_length=120)


class ChangeOwnPasswordDto(BaseModel):
    """Cambio de contraseña propia verificando la contraseña actual."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class AdminUpdateUserDto(BaseModel):
    """Actualización administrativa de rol, nombre o estado activo de un integrante."""

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: UserRole | None = None
    is_active: bool | None = None


class UserResponseDto(BaseModel):
    """Representación pública de un usuario (jamás expone password_hash)."""

    id: UUID
    full_name: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime

    @classmethod
    def from_entity(cls, user: User) -> "UserResponseDto":
        return cls(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at,
        )


class TokenResponseDto(BaseModel):
    """Respuesta exitosa de inicio de sesión con token JWT y perfil del usuario."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponseDto


class TokenPayloadDto(BaseModel):
    """Carga útil decodificada de un token JWT válido."""

    sub: UUID
    role: UserRole

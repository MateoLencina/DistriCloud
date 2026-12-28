"""Entidad de Dominio User con sus invariantes y reglas de negocio (RF-01, RF-02)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.domain.enums import UserRole
from app.domain.exceptions import AuthenticationError, BusinessRuleViolationError


@dataclass
class User:
    """Representa un integrante o administrador con acceso al ERP DistriCloud."""

    full_name: str
    email: str
    password_hash: str
    role: UserRole = UserRole.PARTNER
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.full_name = self.full_name.strip()
        self.email = self.email.strip().lower()

        if len(self.full_name) < 2:
            raise BusinessRuleViolationError(
                "El nombre completo del usuario debe tener al menos 2 caracteres."
            )
        if "@" not in self.email or "." not in self.email.split("@")[-1]:
            raise BusinessRuleViolationError("El email del usuario no tiene un formato válido.")
        if not self.password_hash:
            raise BusinessRuleViolationError("El hash de contraseña no puede estar vacío.")

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN

    def ensure_can_login(self) -> None:
        """Verifica que la cuenta esté habilitada para operar."""
        if not self.is_active:
            raise AuthenticationError("La cuenta de usuario se encuentra deshabilitada.")

    def update_profile(self, full_name: str) -> None:
        clean = full_name.strip()
        if len(clean) < 2:
            raise BusinessRuleViolationError(
                "El nombre completo del usuario debe tener al menos 2 caracteres."
            )
        self.full_name = clean

    def change_password_hash(self, new_hash: str) -> None:
        if not new_hash:
            raise BusinessRuleViolationError("El hash de contraseña no puede estar vacío.")
        self.password_hash = new_hash

    def admin_update(
        self,
        *,
        full_name: str | None = None,
        role: UserRole | None = None,
        is_active: bool | None = None,
    ) -> None:
        if full_name is not None:
            self.update_profile(full_name)
        if role is not None:
            self.role = role
        if is_active is not None:
            self.is_active = is_active

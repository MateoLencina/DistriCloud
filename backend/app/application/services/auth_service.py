"""Casos de uso de Autenticación y Gestión de Usuarios (RF-01, RF-02)."""

from uuid import UUID

from app.application.dtos.auth_dto import (
    AdminUpdateUserDto,
    ChangeOwnPasswordDto,
    CreateUserRequestDto,
    LoginRequestDto,
    TokenResponseDto,
    UpdateOwnProfileDto,
    UserResponseDto,
)
from app.application.interfaces.security import PasswordHasher, TokenProvider
from app.application.interfaces.user_repository import UserRepository
from app.domain.entities.user import User
from app.domain.enums import UserRole
from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)


class AuthService:
    """Orquesta el inicio de sesión, validación de tokens y alta segura de usuarios."""

    MIN_PASSWORD_LENGTH = 8

    def __init__(
        self,
        user_repo: UserRepository,
        password_hasher: PasswordHasher,
        token_provider: TokenProvider,
    ) -> None:
        self._user_repo = user_repo
        self._password_hasher = password_hasher
        self._token_provider = token_provider

    def login(self, dto: LoginRequestDto) -> TokenResponseDto:
        normalized_email = dto.email.strip().lower()
        user = self._user_repo.get_by_email(normalized_email)
        if user is None or not self._password_hasher.verify(dto.password, user.password_hash):
            raise AuthenticationError("Email o contraseña incorrectos.")

        user.ensure_can_login()
        token = self._token_provider.create_access_token(user_id=user.id, role=user.role)
        return TokenResponseDto(
            access_token=token,
            user=UserResponseDto.from_entity(user),
        )

    def get_current_user(self, token: str) -> User:
        payload = self._token_provider.decode_access_token(token)
        user = self._user_repo.get_by_id(payload.sub)
        if user is None:
            raise AuthenticationError("El usuario asociado al token ya no existe.")
        user.ensure_can_login()
        return user

    def register_user(self, dto: CreateUserRequestDto, actor: User) -> UserResponseDto:
        if not actor.is_admin:
            raise AuthorizationError(
                "Solo un usuario con rol ADMIN puede registrar nuevos integrantes."
            )
        return UserResponseDto.from_entity(self._create_and_persist_user(dto))

    def list_users(self, actor: User) -> list[UserResponseDto]:
        if not actor.is_admin:
            raise AuthorizationError("Solo un usuario con rol ADMIN puede listar usuarios.")
        return [UserResponseDto.from_entity(u) for u in self._user_repo.list_all()]

    def update_own_profile(
        self, actor: User, dto: UpdateOwnProfileDto
    ) -> UserResponseDto:
        actor.update_profile(dto.full_name)
        saved = self._user_repo.save(actor)
        return UserResponseDto.from_entity(saved)

    def change_own_password(
        self, actor: User, dto: ChangeOwnPasswordDto
    ) -> UserResponseDto:
        if not self._password_hasher.verify(dto.current_password, actor.password_hash):
            raise BusinessRuleViolationError("La contraseña actual ingresada es incorrecta.")
        if len(dto.new_password) < self.MIN_PASSWORD_LENGTH:
            raise BusinessRuleViolationError(
                f"La nueva contraseña debe tener al menos {self.MIN_PASSWORD_LENGTH} caracteres."
            )
        actor.change_password_hash(self._password_hasher.hash(dto.new_password))
        saved = self._user_repo.save(actor)
        return UserResponseDto.from_entity(saved)

    def admin_update_user(
        self, actor: User, target_user_id: UUID, dto: AdminUpdateUserDto
    ) -> UserResponseDto:
        if not actor.is_admin:
            raise AuthorizationError(
                "Solo un usuario con rol ADMIN puede modificar roles o estados de integrantes."
            )
        target = self._user_repo.get_by_id(target_user_id)
        if target is None:
            raise NotFoundError("El usuario seleccionado no existe.")

        if target.id == actor.id:
            if dto.is_active is False:
                raise BusinessRuleViolationError(
                    "No podés desactivar tu propio usuario administrador."
                )
            if dto.role is not None and dto.role != UserRole.ADMIN:
                raise BusinessRuleViolationError(
                    "No podés quitarte a vos mismo el rol de Administrador."
                )

        target.admin_update(
            full_name=dto.full_name,
            role=dto.role,
            is_active=dto.is_active,
        )
        saved = self._user_repo.save(target)
        return UserResponseDto.from_entity(saved)

    def ensure_initial_admin(
        self, email: str, password: str, full_name: str = "Administrador DistriCloud"
    ) -> User | None:
        """Crea el primer usuario ADMIN únicamente si la base de datos aún no tiene usuarios."""
        if not email.strip() or not password.strip():
            return None
        if self._user_repo.count_all() > 0:
            return None

        dto = CreateUserRequestDto(
            full_name=full_name,
            email=email,
            password=password,
            role=UserRole.ADMIN,
        )
        return self._create_and_persist_user(dto)

    def _create_and_persist_user(self, dto: CreateUserRequestDto) -> User:
        if len(dto.password) < self.MIN_PASSWORD_LENGTH:
            raise BusinessRuleViolationError(
                f"La contraseña debe tener al menos {self.MIN_PASSWORD_LENGTH} caracteres."
            )

        normalized_email = dto.email.strip().lower()
        if self._user_repo.get_by_email(normalized_email) is not None:
            raise DuplicateEntityError(
                f"Ya existe un usuario registrado con el email '{dto.email}'."
            )

        user = User(
            full_name=dto.full_name,
            email=normalized_email,
            password_hash=self._password_hasher.hash(dto.password),
            role=dto.role,
        )
        return self._user_repo.save(user)

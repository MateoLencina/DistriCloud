"""Pruebas unitarias de la entidad User y del caso de uso AuthService (RF-01, RF-02)."""

from uuid import UUID

import pytest

from app.application.dtos.auth_dto import (
    CreateUserRequestDto,
    LoginRequestDto,
    TokenPayloadDto,
)
from app.application.services.auth_service import AuthService
from app.domain.entities.user import User
from app.domain.enums import UserRole
from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BusinessRuleViolationError,
    DuplicateEntityError,
)


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[UUID, User] = {}

    def get_by_id(self, user_id: UUID) -> User | None:
        return self._users.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        return next((u for u in self._users.values() if u.email == normalized), None)

    def list_all(self) -> list[User]:
        return list(self._users.values())

    def count_all(self) -> int:
        return len(self._users)

    def save(self, user: User) -> User:
        self._users[user.id] = user
        return user


class FakePasswordHasher:
    def hash(self, plain_password: str) -> str:
        return f"hashed::{plain_password}"

    def verify(self, plain_password: str, password_hash: str) -> bool:
        return password_hash == f"hashed::{plain_password}"


class FakeTokenProvider:
    def create_access_token(self, user_id: UUID, role: UserRole) -> str:
        return f"token::{user_id}::{role.value}"

    def decode_access_token(self, token: str) -> TokenPayloadDto:
        if not token.startswith("token::"):
            raise AuthenticationError("Token inválido.")
        _, raw_id, raw_role = token.split("::")
        return TokenPayloadDto(sub=UUID(raw_id), role=UserRole(raw_role))


def build_auth_service() -> tuple[AuthService, InMemoryUserRepository]:
    repo = InMemoryUserRepository()
    service = AuthService(
        user_repo=repo,
        password_hasher=FakePasswordHasher(),
        token_provider=FakeTokenProvider(),
    )
    return service, repo


def test_user_entity_normalizes_and_validates_invariants() -> None:
    user = User(
        full_name="  Mateo Lencina  ",
        email="  Mateo@DistriCloud.COM ",
        password_hash="hashed::12345678",
        role=UserRole.ADMIN,
    )
    assert user.full_name == "Mateo Lencina"
    assert user.email == "mateo@districloud.com"
    assert user.is_admin is True

    with pytest.raises(BusinessRuleViolationError):
        User(full_name="A", email="a@b.com", password_hash="hash")

    with pytest.raises(BusinessRuleViolationError):
        User(full_name="Mateo", email="email-invalido", password_hash="hash")

    with pytest.raises(BusinessRuleViolationError):
        User(full_name="Mateo", email="a@b.com", password_hash="")


def test_disabled_user_cannot_login() -> None:
    service, repo = build_auth_service()
    disabled = User(
        full_name="Socio Inactivo",
        email="socio@districloud.com",
        password_hash="hashed::ClaveSegura123",
        is_active=False,
    )
    repo.save(disabled)

    with pytest.raises(AuthenticationError):
        service.login(LoginRequestDto(email="socio@districloud.com", password="ClaveSegura123"))


def test_ensure_initial_admin_is_idempotent_and_allows_login() -> None:
    service, repo = build_auth_service()

    assert service.ensure_initial_admin("", "") is None
    created = service.ensure_initial_admin("admin@districloud.com", "ClaveAdmin123!")
    assert created is not None
    assert created.role == UserRole.ADMIN
    assert repo.count_all() == 1

    # Segunda invocacion no debe duplicar ni fallar
    assert service.ensure_initial_admin("otro@districloud.com", "ClaveAdmin123!") is None
    assert repo.count_all() == 1

    login_res = service.login(
        LoginRequestDto(email="ADMIN@districloud.com", password="ClaveAdmin123!")
    )
    assert login_res.user.email == "admin@districloud.com"
    current = service.get_current_user(login_res.access_token)
    assert current.id == created.id


def test_register_and_list_users_enforce_admin_role_and_uniqueness() -> None:
    service, _ = build_auth_service()
    admin = service.ensure_initial_admin("admin@districloud.com", "ClaveAdmin123!")
    assert admin is not None

    partner_dto = service.register_user(
        CreateUserRequestDto(
            full_name="Socio Reparto",
            email="socio@districloud.com",
            password="ClaveSocio123!",
            role=UserRole.PARTNER,
        ),
        actor=admin,
    )
    assert partner_dto.role == UserRole.PARTNER
    assert len(service.list_users(actor=admin)) == 2

    with pytest.raises(DuplicateEntityError):
        service.register_user(
            CreateUserRequestDto(
                full_name="Duplicado",
                email="SOCIO@districloud.com",
                password="ClaveSocio123!",
            ),
            actor=admin,
        )

    partner_login = service.login(
        LoginRequestDto(email="socio@districloud.com", password="ClaveSocio123!")
    )
    partner_entity = service.get_current_user(partner_login.access_token)

    with pytest.raises(AuthorizationError):
        service.register_user(
            CreateUserRequestDto(
                full_name="Otro",
                email="otro@districloud.com",
                password="ClaveSocio123!",
            ),
            actor=partner_entity,
        )

    with pytest.raises(AuthorizationError):
        service.list_users(actor=partner_entity)


def test_login_and_password_validation_failures() -> None:
    service, _ = build_auth_service()
    admin = service.ensure_initial_admin("admin@districloud.com", "ClaveAdmin123!")
    assert admin is not None

    with pytest.raises(AuthenticationError):
        service.login(LoginRequestDto(email="admin@districloud.com", password="mal"))

    with pytest.raises(AuthenticationError):
        service.login(LoginRequestDto(email="noexiste@districloud.com", password="ClaveAdmin123!"))

    # Validacion defensiva en capa de aplicacion ante DTO construido sin validacion HTTP
    short_pwd_dto = CreateUserRequestDto.model_construct(
        full_name="Socio",
        email="corto@districloud.com",
        password="123",
        role=UserRole.PARTNER,
    )
    with pytest.raises(BusinessRuleViolationError):
        service.register_user(short_pwd_dto, actor=admin)

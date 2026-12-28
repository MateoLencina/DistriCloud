"""Endpoints REST de Autenticación y Gestión de Usuarios (RF-01, RF-02)."""

from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import AuthServiceDep, CurrentUserDep
from app.application.dtos.auth_dto import (
    AdminUpdateUserDto,
    ChangeOwnPasswordDto,
    CreateUserRequestDto,
    LoginRequestDto,
    TokenResponseDto,
    UpdateOwnProfileDto,
    UserResponseDto,
)

router = APIRouter(prefix="/auth", tags=["Auth & Users"])


@router.post(
    "/login",
    response_model=TokenResponseDto,
    summary="Iniciar sesión con email y contraseña (emite token JWT)",
)
def login(payload: LoginRequestDto, auth_service: AuthServiceDep) -> TokenResponseDto:
    return auth_service.login(payload)


@router.get(
    "/me",
    response_model=UserResponseDto,
    summary="Obtener el perfil del usuario actualmente autenticado",
)
def get_me(current_user: CurrentUserDep) -> UserResponseDto:
    return UserResponseDto.from_entity(current_user)


@router.put(
    "/me",
    response_model=UserResponseDto,
    summary="Editar el nombre del propio usuario autenticado",
)
def update_me(
    payload: UpdateOwnProfileDto,
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> UserResponseDto:
    return auth_service.update_own_profile(actor=current_user, dto=payload)


@router.put(
    "/me/password",
    response_model=UserResponseDto,
    summary="Cambiar la contraseña del propio usuario autenticado",
)
def change_my_password(
    payload: ChangeOwnPasswordDto,
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> UserResponseDto:
    return auth_service.change_own_password(actor=current_user, dto=payload)


@router.get(
    "/users",
    response_model=list[UserResponseDto],
    summary="Listar integrantes registrados (solo ADMIN)",
)
def list_users(
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> list[UserResponseDto]:
    return auth_service.list_users(actor=current_user)


@router.post(
    "/users",
    response_model=UserResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un nuevo integrante del negocio (solo ADMIN)",
)
def register_user(
    payload: CreateUserRequestDto,
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> UserResponseDto:
    return auth_service.register_user(payload, actor=current_user)


@router.patch(
    "/users/{user_id}",
    response_model=UserResponseDto,
    summary="Modificar rol, nombre o estado activo de un integrante (solo ADMIN)",
)
def admin_update_user(
    user_id: UUID,
    payload: AdminUpdateUserDto,
    current_user: CurrentUserDep,
    auth_service: AuthServiceDep,
) -> UserResponseDto:
    return auth_service.admin_update_user(
        actor=current_user, target_user_id=user_id, dto=payload
    )

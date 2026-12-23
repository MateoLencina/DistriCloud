"""Implementación SQLAlchemy 2.0 del repositorio de usuarios."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities.user import User
from app.infrastructure.db.models.user_model import UserModel


class SqlAlchemyUserRepository:
    """Persiste y recupera entidades User usando una sesión SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: UUID) -> User | None:
        model = self._session.get(UserModel, user_id)
        return model.to_entity() if model is not None else None

    def get_by_email(self, email: str) -> User | None:
        stmt = select(UserModel).where(UserModel.email == email.strip().lower())
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[User]:
        stmt = select(UserModel).order_by(UserModel.created_at.asc())
        return [model.to_entity() for model in self._session.scalars(stmt).all()]

    def count_all(self) -> int:
        stmt = select(func.count()).select_from(UserModel)
        return int(self._session.scalar(stmt) or 0)

    def save(self, user: User) -> User:
        existing = self._session.get(UserModel, user.id)
        if existing is None:
            model = UserModel.from_entity(user)
            self._session.add(model)
        else:
            existing.full_name = user.full_name
            existing.email = user.email
            existing.password_hash = user.password_hash
            existing.role = user.role.value
            existing.is_active = user.is_active
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

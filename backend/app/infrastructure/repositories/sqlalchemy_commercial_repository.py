"""Implementación SQLAlchemy 2.0 de repositorios de Listas de Precios y Agenda (#60)."""

from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.domain.entities.commercial import AgendaItem, PriceList
from app.infrastructure.db.models.commercial_models import (
    AgendaItemModel,
    PriceListModel,
)
from app.infrastructure.db.models.sales_models import CustomerModel


class SqlAlchemyPriceListRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, price_list_id: UUID) -> PriceList | None:
        model = self._session.get(PriceListModel, price_list_id)
        return model.to_entity() if model is not None else None

    def get_by_name(self, name: str) -> PriceList | None:
        stmt = select(PriceListModel).where(
            func.lower(PriceListModel.name) == name.strip().lower()
        )
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[PriceList]:
        stmt = select(PriceListModel).order_by(PriceListModel.name.asc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, price_list: PriceList) -> PriceList:
        existing = self._session.get(PriceListModel, price_list.id)
        if existing is None:
            model = PriceListModel.from_entity(price_list)
            self._session.add(model)
        else:
            existing.name = price_list.name
            existing.adjustment_percent = price_list.adjustment_percent
            existing.round_commercial = price_list.round_commercial
            existing.is_active = price_list.is_active
            existing.notes = price_list.notes
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

    def delete(self, price_list_id: UUID) -> None:
        self._session.execute(
            update(CustomerModel)
            .where(CustomerModel.price_list_id == price_list_id)
            .values(price_list_id=None)
        )
        self._session.execute(
            delete(PriceListModel).where(PriceListModel.id == price_list_id)
        )
        self._session.commit()


class SqlAlchemyAgendaItemRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, item_id: UUID) -> AgendaItem | None:
        model = self._session.get(AgendaItemModel, item_id)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[AgendaItem]:
        stmt = select(AgendaItemModel).order_by(
            AgendaItemModel.is_completed.asc(),
            AgendaItemModel.due_date.asc(),
            AgendaItemModel.created_at.desc(),
        )
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, item: AgendaItem) -> AgendaItem:
        existing = self._session.get(AgendaItemModel, item.id)
        if existing is None:
            model = AgendaItemModel.from_entity(item)
            self._session.add(model)
        else:
            existing.title = item.title
            existing.kind = item.kind.value
            existing.due_date = item.due_date
            existing.amount = item.amount
            existing.customer_id = item.customer_id
            existing.supplier_id = item.supplier_id
            existing.notes = item.notes
            existing.is_completed = item.is_completed
            existing.completed_at = item.completed_at
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

    def delete(self, item_id: UUID) -> None:
        self._session.execute(
            delete(AgendaItemModel).where(AgendaItemModel.id == item_id)
        )
        self._session.commit()

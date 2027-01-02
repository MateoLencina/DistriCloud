"""Modelos ORM SQLAlchemy 2.0 para price_lists y agenda_items (#60)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.entities.commercial import AgendaItem, PriceList
from app.domain.enums import AgendaItemKind
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class PriceListModel(Base):
    """Tabla price_lists con porcentaje de variación sobre precios de catálogo (#60)."""

    __tablename__ = "price_lists"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    adjustment_percent: Mapped[Decimal] = mapped_column(
        Numeric(7, 2), nullable=False, default=Decimal("0.00")
    )
    round_commercial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> PriceList:
        return PriceList(
            id=self.id,
            name=self.name,
            adjustment_percent=Decimal(self.adjustment_percent),
            round_commercial=self.round_commercial,
            is_active=self.is_active,
            notes=self.notes,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: PriceList) -> "PriceListModel":
        return cls(
            id=entity.id,
            name=entity.name,
            adjustment_percent=entity.adjustment_percent,
            round_commercial=entity.round_commercial,
            is_active=entity.is_active,
            notes=entity.notes,
            created_at=entity.created_at,
        )


class AgendaItemModel(Base):
    """Tabla agenda_items para seguimiento de cheques, vencimientos y tareas (#60)."""

    __tablename__ = "agenda_items"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    customer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    supplier_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_completed: Mapped[bool] = mapped_column(
        Boolean, index=True, nullable=False, default=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> AgendaItem:
        return AgendaItem(
            id=self.id,
            title=self.title,
            kind=AgendaItemKind(self.kind),
            due_date=self.due_date,
            amount=Decimal(self.amount) if self.amount is not None else None,
            customer_id=self.customer_id,
            supplier_id=self.supplier_id,
            notes=self.notes,
            is_completed=self.is_completed,
            completed_at=_ensure_utc(self.completed_at) if self.completed_at else None,
            created_by_id=self.created_by_id,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: AgendaItem) -> "AgendaItemModel":
        return cls(
            id=entity.id,
            title=entity.title,
            kind=entity.kind.value,
            due_date=entity.due_date,
            amount=entity.amount,
            customer_id=entity.customer_id,
            supplier_id=entity.supplier_id,
            notes=entity.notes,
            is_completed=entity.is_completed,
            completed_at=entity.completed_at,
            created_by_id=entity.created_by_id,
            created_at=entity.created_at,
        )

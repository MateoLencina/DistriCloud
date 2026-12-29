"""Modelo ORM SQLAlchemy 2.0 para la tabla promotions (#44)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.entities.promotions import Promotion
from app.domain.enums import PromotionType
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class PromotionModel(Base):
    """Tabla promotions (ofertas temporales, por bulto, MxN, categoría y monto de factura)."""

    __tablename__ = "promotions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    promotion_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    product_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    category_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    promo_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    min_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pack_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    pay_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    threshold_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> Promotion:
        return Promotion(
            id=self.id,
            name=self.name,
            promotion_type=PromotionType(self.promotion_type),
            start_date=self.start_date,
            end_date=self.end_date,
            is_active=self.is_active,
            product_id=self.product_id,
            category_id=self.category_id,
            promo_price=(
                Decimal(self.promo_price) if self.promo_price is not None else None
            ),
            min_quantity=self.min_quantity,
            pack_price=(
                Decimal(self.pack_price) if self.pack_price is not None else None
            ),
            pay_quantity=self.pay_quantity,
            discount_percent=(
                Decimal(self.discount_percent)
                if self.discount_percent is not None
                else None
            ),
            threshold_amount=(
                Decimal(self.threshold_amount)
                if self.threshold_amount is not None
                else None
            ),
            notes=self.notes,
            created_at=_ensure_utc(self.created_at),
        )

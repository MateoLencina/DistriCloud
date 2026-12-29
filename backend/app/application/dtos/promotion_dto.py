"""DTOs de entrada y salida para el módulo de Promociones y Ofertas (#44)."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.promotions import Promotion
from app.domain.enums import PromotionStatus, PromotionType


class SavePromotionDto(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    promotion_type: PromotionType
    start_date: date
    end_date: date | None = None
    is_active: bool = True
    product_id: UUID | None = None
    category_id: UUID | None = None
    promo_price: Decimal | None = None
    min_quantity: int | None = None
    pack_price: Decimal | None = None
    pay_quantity: int | None = None
    discount_percent: Decimal | None = None
    threshold_amount: Decimal | None = None
    notes: str | None = Field(default=None, max_length=255)


class SetPromotionStatusDto(BaseModel):
    is_active: bool


class PromotionResponseDto(BaseModel):
    id: UUID
    name: str
    promotion_type: PromotionType
    status: PromotionStatus
    is_active: bool
    start_date: date
    end_date: date | None
    product_id: UUID | None
    product_code: str | None = None
    product_name: str | None = None
    product_base_price: Decimal | None = None
    category_id: UUID | None
    category_name: str | None = None
    promo_price: Decimal | None
    min_quantity: int | None
    pack_price: Decimal | None
    pay_quantity: int | None
    discount_percent: Decimal | None
    threshold_amount: Decimal | None
    notes: str | None
    created_at: datetime

    @classmethod
    def from_entity(
        cls,
        entity: Promotion,
        *,
        product_info: tuple[str, str, Decimal] | None = None,
        category_name: str | None = None,
        reference_date: date | None = None,
    ) -> "PromotionResponseDto":
        return cls(
            id=entity.id,
            name=entity.name,
            promotion_type=entity.promotion_type,
            status=entity.effective_status(reference_date),
            is_active=entity.is_active,
            start_date=entity.start_date,
            end_date=entity.end_date,
            product_id=entity.product_id,
            product_code=product_info[0] if product_info else None,
            product_name=product_info[1] if product_info else None,
            product_base_price=product_info[2] if product_info else None,
            category_id=entity.category_id,
            category_name=category_name,
            promo_price=entity.promo_price,
            min_quantity=entity.min_quantity,
            pack_price=entity.pack_price,
            pay_quantity=entity.pay_quantity,
            discount_percent=entity.discount_percent,
            threshold_amount=entity.threshold_amount,
            notes=entity.notes,
            created_at=entity.created_at,
        )

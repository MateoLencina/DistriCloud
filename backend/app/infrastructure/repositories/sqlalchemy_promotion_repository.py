"""Implementación SQLAlchemy 2.0 del repositorio de Promociones (#44)."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.domain.entities.promotions import Promotion
from app.infrastructure.db.models.promotion_models import PromotionModel


class SqlAlchemyPromotionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, promotion_id: UUID) -> Promotion | None:
        model = self._session.get(PromotionModel, promotion_id)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[Promotion]:
        stmt = select(PromotionModel).order_by(
            PromotionModel.created_at.desc(),
            PromotionModel.name.asc(),
        )
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, promotion: Promotion) -> Promotion:
        existing = self._session.get(PromotionModel, promotion.id)
        if existing is None:
            model = PromotionModel(
                id=promotion.id,
                name=promotion.name,
                promotion_type=promotion.promotion_type.value,
                start_date=promotion.start_date,
                end_date=promotion.end_date,
                is_active=promotion.is_active,
                product_id=promotion.product_id,
                category_id=promotion.category_id,
                promo_price=promotion.promo_price,
                min_quantity=promotion.min_quantity,
                pack_price=promotion.pack_price,
                pay_quantity=promotion.pay_quantity,
                discount_percent=promotion.discount_percent,
                threshold_amount=promotion.threshold_amount,
                notes=promotion.notes,
                created_at=promotion.created_at,
            )
            self._session.add(model)
        else:
            existing.name = promotion.name
            existing.promotion_type = promotion.promotion_type.value
            existing.start_date = promotion.start_date
            existing.end_date = promotion.end_date
            existing.is_active = promotion.is_active
            existing.product_id = promotion.product_id
            existing.category_id = promotion.category_id
            existing.promo_price = promotion.promo_price
            existing.min_quantity = promotion.min_quantity
            existing.pack_price = promotion.pack_price
            existing.pay_quantity = promotion.pay_quantity
            existing.discount_percent = promotion.discount_percent
            existing.threshold_amount = promotion.threshold_amount
            existing.notes = promotion.notes
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

    def delete(self, promotion_id: UUID) -> None:
        self._session.execute(
            delete(PromotionModel).where(PromotionModel.id == promotion_id)
        )
        self._session.commit()

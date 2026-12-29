"""Casos de uso de gestión y vigencia automática de Promociones y Ofertas (#44)."""

from decimal import Decimal
from uuid import UUID

from app.application.dtos.promotion_dto import PromotionResponseDto, SavePromotionDto
from app.application.interfaces.catalog_repository import (
    CategoryRepository,
    ProductRepository,
)
from app.application.interfaces.promotion_repository import PromotionRepository
from app.domain.entities.promotions import Promotion, today_argentina
from app.domain.enums import PromotionStatus
from app.domain.exceptions import NotFoundError


class PromotionService:
    """Orquesta alta, edición, pausa/activación y resolución de ofertas vigentes."""

    def __init__(
        self,
        promotion_repo: PromotionRepository,
        product_repo: ProductRepository,
        category_repo: CategoryRepository,
    ) -> None:
        self._promotion_repo = promotion_repo
        self._product_repo = product_repo
        self._category_repo = category_repo

    def list_promotions(self, only_active: bool = False) -> list[PromotionResponseDto]:
        today = today_argentina()
        products_map: dict[UUID, tuple[str, str, Decimal]] = {
            p.id: (
                p.code,
                p.name,
                p.sale_price if p.sale_price is not None else Decimal("0.00"),
            )
            for p in self._product_repo.list_all()
        }
        categories_map: dict[UUID, str] = {
            c.id: c.name for c in self._category_repo.list_all()
        }

        items = self._promotion_repo.list_all()
        result: list[PromotionResponseDto] = []
        for promo in items:
            if only_active and promo.effective_status(today) != PromotionStatus.ACTIVE:
                continue
            result.append(
                PromotionResponseDto.from_entity(
                    promo,
                    product_info=(
                        products_map.get(promo.product_id)
                        if promo.product_id is not None
                        else None
                    ),
                    category_name=(
                        categories_map.get(promo.category_id)
                        if promo.category_id is not None
                        else None
                    ),
                    reference_date=today,
                )
            )
        return result

    def create_promotion(self, dto: SavePromotionDto) -> PromotionResponseDto:
        prod_info, cat_name = self._validate_references(dto.product_id, dto.category_id)
        entity = Promotion(
            name=dto.name,
            promotion_type=dto.promotion_type,
            start_date=dto.start_date,
            end_date=dto.end_date,
            is_active=dto.is_active,
            product_id=dto.product_id,
            category_id=dto.category_id,
            promo_price=dto.promo_price,
            min_quantity=dto.min_quantity,
            pack_price=dto.pack_price,
            pay_quantity=dto.pay_quantity,
            discount_percent=dto.discount_percent,
            threshold_amount=dto.threshold_amount,
            notes=dto.notes,
        )
        saved = self._promotion_repo.save(entity)
        return PromotionResponseDto.from_entity(
            saved,
            product_info=prod_info,
            category_name=cat_name,
        )

    def update_promotion(
        self, promotion_id: UUID, dto: SavePromotionDto
    ) -> PromotionResponseDto:
        existing = self._promotion_repo.get_by_id(promotion_id)
        if existing is None:
            raise NotFoundError("La promoción solicitada no existe.")

        prod_info, cat_name = self._validate_references(dto.product_id, dto.category_id)
        existing.update(
            name=dto.name,
            promotion_type=dto.promotion_type,
            start_date=dto.start_date,
            end_date=dto.end_date,
            is_active=dto.is_active,
            product_id=dto.product_id,
            category_id=dto.category_id,
            promo_price=dto.promo_price,
            min_quantity=dto.min_quantity,
            pack_price=dto.pack_price,
            pay_quantity=dto.pay_quantity,
            discount_percent=dto.discount_percent,
            threshold_amount=dto.threshold_amount,
            notes=dto.notes,
        )
        saved = self._promotion_repo.save(existing)
        return PromotionResponseDto.from_entity(
            saved,
            product_info=prod_info,
            category_name=cat_name,
        )

    def set_promotion_status(
        self, promotion_id: UUID, is_active: bool
    ) -> PromotionResponseDto:
        existing = self._promotion_repo.get_by_id(promotion_id)
        if existing is None:
            raise NotFoundError("La promoción solicitada no existe.")
        existing.set_active(is_active)
        saved = self._promotion_repo.save(existing)
        prod_info, cat_name = self._resolve_optional_references(
            saved.product_id, saved.category_id
        )
        return PromotionResponseDto.from_entity(
            saved,
            product_info=prod_info,
            category_name=cat_name,
        )

    def delete_promotion(self, promotion_id: UUID) -> None:
        existing = self._promotion_repo.get_by_id(promotion_id)
        if existing is None:
            raise NotFoundError("La promoción solicitada no existe.")
        self._promotion_repo.delete(promotion_id)

    def _validate_references(
        self,
        product_id: UUID | None,
        category_id: UUID | None,
    ) -> tuple[tuple[str, str, Decimal] | None, str | None]:
        prod_info: tuple[str, str, Decimal] | None = None
        cat_name: str | None = None

        if product_id is not None:
            prod = self._product_repo.get_by_id(product_id)
            if prod is None:
                raise NotFoundError("El producto seleccionado para la oferta no existe.")
            prod_info = (
                prod.code,
                prod.name,
                prod.sale_price if prod.sale_price is not None else Decimal("0.00"),
            )

        if category_id is not None:
            cat = self._category_repo.get_by_id(category_id)
            if cat is None:
                raise NotFoundError("La categoría seleccionada para la oferta no existe.")
            cat_name = cat.name

        return prod_info, cat_name

    def _resolve_optional_references(
        self,
        product_id: UUID | None,
        category_id: UUID | None,
    ) -> tuple[tuple[str, str, Decimal] | None, str | None]:
        prod_info: tuple[str, str, Decimal] | None = None
        cat_name: str | None = None
        if product_id is not None:
            prod = self._product_repo.get_by_id(product_id)
            if prod is not None:
                prod_info = (
                    prod.code,
                    prod.name,
                    prod.sale_price if prod.sale_price is not None else Decimal("0.00"),
                )
        if category_id is not None:
            cat = self._category_repo.get_by_id(category_id)
            if cat is not None:
                cat_name = cat.name
        return prod_info, cat_name

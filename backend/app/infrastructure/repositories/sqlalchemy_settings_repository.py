"""Implementación SQLAlchemy 2.0 del repositorio singleton SystemSettings (#38)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.settings import SystemSettings
from app.infrastructure.db.models.settings_models import SystemSettingsModel


class SqlAlchemySystemSettingsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_singleton(self) -> SystemSettings | None:
        stmt = select(SystemSettingsModel).limit(1)
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def save(self, settings: SystemSettings) -> SystemSettings:
        existing = self._session.get(SystemSettingsModel, settings.id)
        if existing is None:
            existing = self._session.scalar(select(SystemSettingsModel).limit(1))

        if existing is None:
            model = SystemSettingsModel(
                id=settings.id,
                company_name=settings.company_name,
                company_phone=settings.company_phone,
                company_address=settings.company_address,
                company_email=settings.company_email,
                default_margin_percent=settings.default_margin_percent,
                price_rounding_step=settings.price_rounding_step,
                allow_negative_stock_delivery=settings.allow_negative_stock_delivery,
                default_min_stock_alert=settings.default_min_stock_alert,
                default_order_initial_status=settings.default_order_initial_status.value,
                sale_order_prefix=settings.sale_order_prefix,
                purchase_order_prefix=settings.purchase_order_prefix,
                hide_cancelled_orders_by_default=settings.hide_cancelled_orders_by_default,
                show_order_margin_preview=settings.show_order_margin_preview,
                default_cash_account_id=settings.default_cash_account_id,
                invoice_design=settings.invoice_design.to_dict(),
                updated_at=settings.updated_at,
            )
            self._session.add(model)
        else:
            existing.company_name = settings.company_name
            existing.company_phone = settings.company_phone
            existing.company_address = settings.company_address
            existing.company_email = settings.company_email
            existing.default_margin_percent = settings.default_margin_percent
            existing.price_rounding_step = settings.price_rounding_step
            existing.allow_negative_stock_delivery = settings.allow_negative_stock_delivery
            existing.default_min_stock_alert = settings.default_min_stock_alert
            existing.default_order_initial_status = settings.default_order_initial_status.value
            existing.sale_order_prefix = settings.sale_order_prefix
            existing.purchase_order_prefix = settings.purchase_order_prefix
            existing.hide_cancelled_orders_by_default = settings.hide_cancelled_orders_by_default
            existing.show_order_margin_preview = settings.show_order_margin_preview
            existing.default_cash_account_id = settings.default_cash_account_id
            existing.invoice_design = settings.invoice_design.to_dict()
            existing.updated_at = settings.updated_at
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

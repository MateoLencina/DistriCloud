"""Implementación SQLAlchemy 2.0 de repositorios de Clientes y Pedidos de Venta."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.domain.entities.sales import Customer, SaleOrder
from app.domain.enums import ArgentineInvoiceType, OrderDeliveryStatus
from app.infrastructure.db.models.account_models import (
    CreditNoteLineModel,
    CreditNoteModel,
)
from app.infrastructure.db.models.cash_models import CashMovementModel
from app.infrastructure.db.models.sales_models import (
    CustomerModel,
    SaleOrderLineModel,
    SaleOrderModel,
)


class SqlAlchemyCustomerRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, customer_id: UUID) -> Customer | None:
        model = self._session.get(CustomerModel, customer_id)
        return model.to_entity() if model is not None else None

    def get_by_name(self, name: str) -> Customer | None:
        stmt = select(CustomerModel).where(
            func.lower(CustomerModel.name) == name.strip().lower()
        )
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[Customer]:
        stmt = select(CustomerModel).order_by(CustomerModel.name.asc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, customer: Customer) -> Customer:
        existing = self._session.get(CustomerModel, customer.id)
        if existing is None:
            model = CustomerModel.from_entity(customer)
            self._session.add(model)
        else:
            existing.name = customer.name
            existing.city = customer.city
            existing.address = customer.address
            existing.phone = customer.phone
            existing.email = customer.email
            existing.tax_id = customer.tax_id
            existing.tax_condition = (
                customer.tax_condition.value if customer.tax_condition else None
            )
            existing.price_list_id = customer.price_list_id
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

    def has_active_orders(self, customer_id: UUID) -> bool:
        cancelled = OrderDeliveryStatus.CANCELLED.value
        stmt = (
            select(func.count())
            .select_from(SaleOrderModel)
            .where(
                SaleOrderModel.customer_id == customer_id,
                or_(
                    SaleOrderModel.delivery_status != cancelled,
                    SaleOrderModel.paid_amount > Decimal("0.00"),
                    SaleOrderModel.cae.is_not(None),
                ),
            )
        )
        if (self._session.scalar(stmt) or 0) > 0:
            return True
        cn_stmt = (
            select(func.count())
            .select_from(CreditNoteModel)
            .where(CreditNoteModel.customer_id == customer_id)
        )
        return (self._session.scalar(cn_stmt) or 0) > 0

    def delete(self, customer_id: UUID) -> None:
        cancelled_ids = list(
            self._session.scalars(
                select(SaleOrderModel.id).where(SaleOrderModel.customer_id == customer_id)
            ).all()
        )
        if cancelled_ids:
            self._session.execute(
                delete(SaleOrderLineModel).where(
                    SaleOrderLineModel.sale_order_id.in_(cancelled_ids)
                )
            )
            self._session.execute(
                delete(SaleOrderModel).where(SaleOrderModel.id.in_(cancelled_ids))
            )
        self._session.execute(delete(CustomerModel).where(CustomerModel.id == customer_id))
        self._session.commit()


class SqlAlchemySaleOrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, order_id: UUID) -> SaleOrder | None:
        model = self._session.get(SaleOrderModel, order_id)
        return model.to_entity() if model is not None else None

    def next_order_number(self, prefix: str = "S") -> str:
        clean_prefix = prefix.strip().upper() or "S"
        stmt = select(SaleOrderModel.order_number)
        numbers = self._session.scalars(stmt).all()
        max_seq = 0
        for num in numbers:
            if num.startswith(clean_prefix):
                tail = num[len(clean_prefix) :]
                if tail.isdigit():
                    max_seq = max(max_seq, int(tail))
        return f"{clean_prefix}{max_seq + 1:05d}"

    def next_fiscal_voucher_number(self, invoice_type: ArgentineInvoiceType) -> int:
        stmt = select(func.max(SaleOrderModel.fiscal_voucher_number)).where(
            SaleOrderModel.invoice_type == invoice_type.value
        )
        current_max = self._session.scalar(stmt)
        return int(current_max or 0) + 1

    def list_all(
        self,
        customer_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
    ) -> list[SaleOrder]:
        stmt = select(SaleOrderModel)
        if customer_id is not None:
            stmt = stmt.where(SaleOrderModel.customer_id == customer_id)
        if delivery_status is not None:
            stmt = stmt.where(SaleOrderModel.delivery_status == delivery_status.value)
        stmt = stmt.order_by(SaleOrderModel.created_at.desc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, order: SaleOrder, commit: bool = True) -> SaleOrder:
        existing = self._session.get(SaleOrderModel, order.id)
        if existing is None:
            order_num = order.order_number or self.next_order_number()
            model = SaleOrderModel(
                id=order.id,
                order_number=order_num,
                invoice_type=order.invoice_type.value,
                fiscal_voucher_number=order.fiscal_voucher_number,
                cae=order.cae,
                cae_due_date=order.cae_due_date,
                customer_id=order.customer_id,
                delivery_status=order.delivery_status.value,
                subtotal_amount=order.subtotal_amount,
                global_discount_percent=order.global_discount_percent,
                global_discount_amount=order.global_discount_amount,
                discount_amount=order.discount_amount,
                total_amount=order.total_amount,
                paid_amount=order.paid_amount,
                notes=order.notes,
                created_by_id=order.created_by_id,
                created_at=order.created_at,
                delivered_at=order.delivered_at,
                lines=[
                    SaleOrderLineModel(
                        id=line.id,
                        sale_order_id=order.id,
                        product_id=line.product_id,
                        description=line.description,
                        is_promo_line=line.is_promo_line,
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                        discount_percent=line.discount_percent,
                        unit_cost_snapshot=line.unit_cost_snapshot,
                        vat_rate=line.vat_rate,
                    )
                    for line in order.lines
                ],
            )
            self._session.add(model)
        else:
            existing.customer_id = order.customer_id
            existing.invoice_type = order.invoice_type.value
            existing.fiscal_voucher_number = order.fiscal_voucher_number
            existing.cae = order.cae
            existing.cae_due_date = order.cae_due_date
            existing.delivery_status = order.delivery_status.value
            existing.subtotal_amount = order.subtotal_amount
            existing.global_discount_percent = order.global_discount_percent
            existing.global_discount_amount = order.global_discount_amount
            existing.discount_amount = order.discount_amount
            existing.total_amount = order.total_amount
            existing.paid_amount = order.paid_amount
            existing.notes = order.notes
            existing.delivered_at = order.delivered_at
            existing_line_ids = [ln.id for ln in existing.lines]
            incoming_line_ids = [ln.id for ln in order.lines]
            if existing_line_ids != incoming_line_ids or len(existing.lines) != len(order.lines):
                existing.lines.clear()
                self._session.flush()
                existing.lines.extend(
                    SaleOrderLineModel(
                        id=line.id,
                        sale_order_id=order.id,
                        product_id=line.product_id,
                        description=line.description,
                        is_promo_line=line.is_promo_line,
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                        discount_percent=line.discount_percent,
                        unit_cost_snapshot=line.unit_cost_snapshot,
                        vat_rate=line.vat_rate,
                    )
                    for line in order.lines
                )
            model = existing

        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()

    def delete(self, order_id: UUID, commit: bool = True) -> None:
        """Elimina físicamente el pedido sin alterar stock ni saldos de caja."""
        self._session.execute(
            update(CashMovementModel)
            .where(CashMovementModel.sale_order_id == order_id)
            .values(sale_order_id=None)
        )
        cn_ids = list(
            self._session.scalars(
                select(CreditNoteModel.id).where(CreditNoteModel.sale_order_id == order_id)
            ).all()
        )
        if cn_ids:
            self._session.execute(
                delete(CreditNoteLineModel).where(
                    CreditNoteLineModel.credit_note_id.in_(cn_ids)
                )
            )
            self._session.execute(
                delete(CreditNoteModel).where(CreditNoteModel.id.in_(cn_ids))
            )
        self._session.execute(
            delete(SaleOrderLineModel).where(SaleOrderLineModel.sale_order_id == order_id)
        )
        self._session.execute(delete(SaleOrderModel).where(SaleOrderModel.id == order_id))
        if commit:
            self._session.commit()
        else:
            self._session.flush()

    def commit(self) -> None:
        self._session.commit()

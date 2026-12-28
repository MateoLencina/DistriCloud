"""Implementación SQLAlchemy 2.0 de repositorios de Clientes y Pedidos de Venta."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities.sales import Customer, SaleOrder
from app.domain.enums import ArgentineInvoiceType, OrderDeliveryStatus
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
            existing.address = customer.address
            existing.phone = customer.phone
            existing.email = customer.email
            existing.tax_id = customer.tax_id
            existing.tax_condition = (
                customer.tax_condition.value if customer.tax_condition else None
            )
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()


class SqlAlchemySaleOrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, order_id: UUID) -> SaleOrder | None:
        model = self._session.get(SaleOrderModel, order_id)
        return model.to_entity() if model is not None else None

    def next_order_number(self) -> str:
        stmt = select(SaleOrderModel.order_number)
        numbers = self._session.scalars(stmt).all()
        max_seq = 0
        for num in numbers:
            if num.startswith("S") and num[1:].isdigit():
                max_seq = max(max_seq, int(num[1:]))
        return f"S{max_seq + 1:05d}"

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
            model = existing

        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()

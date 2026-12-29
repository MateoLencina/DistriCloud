"""Implementación SQLAlchemy 2.0 de repositorios de Proveedores y Pedidos de Compra."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.domain.entities.purchases import PurchaseOrder, Supplier
from app.domain.enums import OrderDeliveryStatus
from app.infrastructure.db.models.account_models import (
    CreditNoteLineModel,
    CreditNoteModel,
)
from app.infrastructure.db.models.cash_models import CashMovementModel
from app.infrastructure.db.models.purchase_models import (
    PurchaseOrderLineModel,
    PurchaseOrderModel,
    SupplierModel,
)


class SqlAlchemySupplierRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, supplier_id: UUID) -> Supplier | None:
        model = self._session.get(SupplierModel, supplier_id)
        return model.to_entity() if model is not None else None

    def get_by_name(self, name: str) -> Supplier | None:
        stmt = select(SupplierModel).where(
            func.lower(SupplierModel.name) == name.strip().lower()
        )
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[Supplier]:
        stmt = select(SupplierModel).order_by(SupplierModel.name.asc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, supplier: Supplier) -> Supplier:
        existing = self._session.get(SupplierModel, supplier.id)
        if existing is None:
            model = SupplierModel.from_entity(supplier)
            self._session.add(model)
        else:
            existing.name = supplier.name
            existing.city = supplier.city
            existing.tax_id = supplier.tax_id
            existing.tax_condition = (
                supplier.tax_condition.value if supplier.tax_condition else None
            )
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

    def has_active_orders(self, supplier_id: UUID) -> bool:
        cancelled = OrderDeliveryStatus.CANCELLED.value
        stmt = (
            select(func.count())
            .select_from(PurchaseOrderModel)
            .where(
                PurchaseOrderModel.supplier_id == supplier_id,
                or_(
                    PurchaseOrderModel.delivery_status != cancelled,
                    PurchaseOrderModel.paid_amount > Decimal("0.00"),
                ),
            )
        )
        if (self._session.scalar(stmt) or 0) > 0:
            return True
        cn_stmt = (
            select(func.count())
            .select_from(CreditNoteModel)
            .where(CreditNoteModel.supplier_id == supplier_id)
        )
        return (self._session.scalar(cn_stmt) or 0) > 0

    def delete(self, supplier_id: UUID) -> None:
        cancelled_ids = list(
            self._session.scalars(
                select(PurchaseOrderModel.id).where(PurchaseOrderModel.supplier_id == supplier_id)
            ).all()
        )
        if cancelled_ids:
            self._session.execute(
                delete(PurchaseOrderLineModel).where(
                    PurchaseOrderLineModel.purchase_order_id.in_(cancelled_ids)
                )
            )
            self._session.execute(
                delete(PurchaseOrderModel).where(PurchaseOrderModel.id.in_(cancelled_ids))
            )
        self._session.execute(delete(SupplierModel).where(SupplierModel.id == supplier_id))
        self._session.commit()


class SqlAlchemyPurchaseOrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, order_id: UUID) -> PurchaseOrder | None:
        model = self._session.get(PurchaseOrderModel, order_id)
        return model.to_entity() if model is not None else None

    def next_order_number(self, prefix: str = "P") -> str:
        clean_prefix = prefix.strip().upper() or "P"
        stmt = select(PurchaseOrderModel.order_number)
        numbers = self._session.scalars(stmt).all()
        max_seq = 0
        for num in numbers:
            if num.startswith(clean_prefix):
                tail = num[len(clean_prefix) :]
                if tail.isdigit():
                    max_seq = max(max_seq, int(tail))
        return f"{clean_prefix}{max_seq + 1:05d}"

    def list_all(
        self,
        supplier_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
    ) -> list[PurchaseOrder]:
        stmt = select(PurchaseOrderModel)
        if supplier_id is not None:
            stmt = stmt.where(PurchaseOrderModel.supplier_id == supplier_id)
        if delivery_status is not None:
            stmt = stmt.where(PurchaseOrderModel.delivery_status == delivery_status.value)
        stmt = stmt.order_by(PurchaseOrderModel.created_at.desc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, order: PurchaseOrder, commit: bool = True) -> PurchaseOrder:
        existing = self._session.get(PurchaseOrderModel, order.id)
        if existing is None:
            order_num = order.order_number or self.next_order_number()
            model = PurchaseOrderModel(
                id=order.id,
                order_number=order_num,
                invoice_type=order.invoice_type.value,
                supplier_id=order.supplier_id,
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
                    PurchaseOrderLineModel(
                        id=line.id,
                        purchase_order_id=order.id,
                        product_id=line.product_id,
                        quantity=line.quantity,
                        unit_cost=line.unit_cost,
                        discount_percent=line.discount_percent,
                        vat_rate=line.vat_rate,
                    )
                    for line in order.lines
                ],
            )
            self._session.add(model)
        else:
            existing.supplier_id = order.supplier_id
            existing.invoice_type = order.invoice_type.value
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
                    PurchaseOrderLineModel(
                        id=line.id,
                        purchase_order_id=order.id,
                        product_id=line.product_id,
                        quantity=line.quantity,
                        unit_cost=line.unit_cost,
                        discount_percent=line.discount_percent,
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
        """Elimina físicamente el pedido de compra sin alterar stock ni saldos de caja."""
        self._session.execute(
            update(CashMovementModel)
            .where(CashMovementModel.purchase_order_id == order_id)
            .values(purchase_order_id=None)
        )
        cn_ids = list(
            self._session.scalars(
                select(CreditNoteModel.id).where(
                    CreditNoteModel.purchase_order_id == order_id
                )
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
            delete(PurchaseOrderLineModel).where(
                PurchaseOrderLineModel.purchase_order_id == order_id
            )
        )
        self._session.execute(
            delete(PurchaseOrderModel).where(PurchaseOrderModel.id == order_id)
        )
        if commit:
            self._session.commit()
        else:
            self._session.flush()

    def commit(self) -> None:
        self._session.commit()

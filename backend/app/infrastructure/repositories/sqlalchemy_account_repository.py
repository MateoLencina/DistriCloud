"""Implementación SQLAlchemy 2.0 del repositorio de Notas de Crédito (#50)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.accounts import CreditNote
from app.domain.enums import OrderType
from app.infrastructure.db.models.account_models import (
    CreditNoteLineModel,
    CreditNoteModel,
)


class SqlAlchemyCreditNoteRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, credit_note_id: UUID) -> CreditNote | None:
        model = self._session.get(CreditNoteModel, credit_note_id)
        return model.to_entity() if model is not None else None

    def next_credit_note_number(self, prefix: str) -> str:
        clean_prefix = prefix.strip().upper() or "NC-"
        stmt = select(CreditNoteModel.credit_note_number)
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
        order_type: OrderType | None = None,
        customer_id: UUID | None = None,
        supplier_id: UUID | None = None,
    ) -> list[CreditNote]:
        stmt = select(CreditNoteModel)
        if order_type is not None:
            stmt = stmt.where(CreditNoteModel.order_type == order_type.value)
        if customer_id is not None:
            stmt = stmt.where(CreditNoteModel.customer_id == customer_id)
        if supplier_id is not None:
            stmt = stmt.where(CreditNoteModel.supplier_id == supplier_id)
        stmt = stmt.order_by(CreditNoteModel.created_at.desc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, credit_note: CreditNote, commit: bool = True) -> CreditNote:
        default_prefix = (
            "NCV-" if credit_note.order_type == OrderType.SALE else "NCC-"
        )
        note_number = credit_note.credit_note_number or self.next_credit_note_number(
            default_prefix
        )
        model = CreditNoteModel(
            id=credit_note.id,
            credit_note_number=note_number,
            order_type=credit_note.order_type.value,
            customer_id=credit_note.customer_id,
            supplier_id=credit_note.supplier_id,
            sale_order_id=credit_note.sale_order_id,
            purchase_order_id=credit_note.purchase_order_id,
            settlement_mode=credit_note.settlement_mode.value,
            restock_items=credit_note.restock_items,
            total_amount=credit_note.total_amount,
            applied_to_debt_amount=credit_note.applied_to_debt_amount,
            cash_refund_amount=credit_note.cash_refund_amount,
            cash_account_id=credit_note.cash_account_id,
            reason=credit_note.reason,
            created_by_id=credit_note.created_by_id,
            created_at=credit_note.created_at,
            lines=[
                CreditNoteLineModel(
                    id=line.id,
                    credit_note_id=credit_note.id,
                    product_id=line.product_id,
                    quantity=line.quantity,
                    unit_amount=line.unit_amount,
                    unit_cost_snapshot=line.unit_cost_snapshot,
                )
                for line in credit_note.lines
            ],
        )
        self._session.add(model)
        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()

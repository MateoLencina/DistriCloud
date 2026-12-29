"""Contrato de persistencia para Devoluciones y Notas de Crédito (#50)."""

from typing import Protocol
from uuid import UUID

from app.domain.entities.accounts import CreditNote
from app.domain.enums import OrderType


class CreditNoteRepository(Protocol):
    def get_by_id(self, credit_note_id: UUID) -> CreditNote | None: ...

    def next_credit_note_number(self, prefix: str) -> str: ...

    def list_all(
        self,
        order_type: OrderType | None = None,
        customer_id: UUID | None = None,
        supplier_id: UUID | None = None,
    ) -> list[CreditNote]: ...

    def save(self, credit_note: CreditNote, commit: bool = True) -> CreditNote: ...

"""DTOs de Aplicación para Contactos 360°, Cuenta Corriente FIFO y Notas de Crédito (#50)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.accounts import CreditNote
from app.domain.enums import (
    CreditSettlementMode,
    OrderDeliveryStatus,
    OrderType,
    PaymentStatus,
    TaxCondition,
)

PartyKind = Literal["CUSTOMER", "SUPPLIER"]
StatementEntryKind = Literal["ORDER", "PAYMENT", "CREDIT_NOTE", "REFUND", "ADVANCE"]


class AccountDirectoryItemDto(BaseModel):
    """Ficha resumida 360° de un Cliente o Proveedor en el Directorio Unificado."""

    party_id: UUID
    party_type: PartyKind
    name: str
    city: str | None
    address: str | None
    phone: str | None
    email: str | None
    tax_id: str | None
    tax_condition: TaxCondition | None
    orders_count: int
    open_orders_count: int
    total_billed: Decimal
    total_paid: Decimal
    total_credited: Decimal
    pending_debt: Decimal
    credit_in_favor: Decimal
    net_balance: Decimal
    last_activity_at: datetime | None


class AccountsDirectoryOverviewDto(BaseModel):
    """Resumen consolidado del directorio 360° de contactos y cuentas corrientes."""

    total_receivable: Decimal
    total_payable: Decimal
    customers_with_debt_count: int
    suppliers_with_debt_count: int
    credit_notes_count: int
    items: list[AccountDirectoryItemDto]


class OpenOrderLinePreviewDto(BaseModel):
    """Renglón de un pedido abierto o reciente para precargar devoluciones con 1 clic."""

    product_id: UUID
    product_code: str
    product_name: str
    quantity: int
    unit_amount: Decimal


class OpenOrderBalanceDto(BaseModel):
    """Comprobante del contacto para vista previa FIFO o vinculación de Nota de Crédito."""

    order_id: UUID
    order_number: str
    created_at: datetime
    delivery_status: OrderDeliveryStatus
    payment_status: PaymentStatus
    total_amount: Decimal
    paid_amount: Decimal
    remaining_amount: Decimal
    lines: list[OpenOrderLinePreviewDto]


class StatementEntryDto(BaseModel):
    """Asiento cronológico del Extracto de Cuenta Corriente (Partner Ledger)."""

    occurred_at: datetime
    entry_type: StatementEntryKind
    reference: str
    description: str
    debit: Decimal
    credit: Decimal
    running_balance: Decimal


class AccountStatementDto(BaseModel):
    """Extracto completo e imprimible de Cuenta Corriente de un Cliente o Proveedor."""

    company_name: str
    party_id: UUID
    party_type: PartyKind
    party_name: str
    tax_id: str | None
    tax_condition: TaxCondition | None
    city: str | None
    address: str | None
    phone: str | None
    email: str | None
    start_date: date | None
    end_date: date | None
    opening_balance: Decimal
    total_debit: Decimal
    total_credit: Decimal
    closing_balance: Decimal
    orders_count: int
    open_orders_count: int
    recent_orders: list[OpenOrderBalanceDto]
    entries: list[StatementEntryDto]


class FifoAccountPaymentDto(BaseModel):
    """Solicitud de Cobro o Pago Global 'A Cuenta' con imputación automática FIFO."""

    cash_account_id: UUID
    amount: Decimal = Field(gt=Decimal("0"))
    description: str | None = Field(default=None, max_length=180)


class FifoAllocationItemDto(BaseModel):
    """Detalle de cuánto se imputó sobre cada pedido abierto en el proceso FIFO."""

    order_id: UUID
    order_number: str
    applied_amount: Decimal
    remaining_after: Decimal
    payment_status_after: PaymentStatus


class FifoPaymentResultDto(BaseModel):
    """Resultado auditable del Cobro / Pago a Cuenta con distribución FIFO."""

    party_id: UUID
    party_type: PartyKind
    party_name: str
    total_amount: Decimal
    applied_to_orders_amount: Decimal
    advance_credit_amount: Decimal
    allocations: list[FifoAllocationItemDto]


class CreateCreditNoteLineDto(BaseModel):
    """Renglón de producto devuelto al emitir una Nota de Crédito."""

    product_id: UUID
    quantity: int = Field(gt=0)
    unit_amount: Decimal = Field(gt=Decimal("0"))


class CreateCreditNoteDto(BaseModel):
    """Solicitud de alta de Nota de Crédito / Devolución de Venta o Compra."""

    order_type: OrderType
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    sale_order_id: UUID | None = None
    purchase_order_id: UUID | None = None
    settlement_mode: CreditSettlementMode = CreditSettlementMode.ACCOUNT_CREDIT
    cash_account_id: UUID | None = None
    restock_items: bool = True
    reason: str | None = Field(default=None, max_length=255)
    lines: list[CreateCreditNoteLineDto] = Field(min_length=1)


class CreditNoteLineResponseDto(BaseModel):
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    quantity: int
    unit_amount: Decimal
    line_total: Decimal


class CreditNoteResponseDto(BaseModel):
    id: UUID
    credit_note_number: str
    order_type: OrderType
    customer_id: UUID | None
    supplier_id: UUID | None
    party_name: str
    sale_order_id: UUID | None
    purchase_order_id: UUID | None
    related_order_number: str | None
    settlement_mode: CreditSettlementMode
    restock_items: bool
    total_amount: Decimal
    applied_to_debt_amount: Decimal
    cash_refund_amount: Decimal
    unapplied_credit_amount: Decimal
    reason: str | None
    created_at: datetime
    lines: list[CreditNoteLineResponseDto]

    @classmethod
    def from_entity(
        cls,
        note: CreditNote,
        *,
        party_name: str,
        related_order_number: str | None,
        products_info: dict[UUID, tuple[str, str]],
    ) -> "CreditNoteResponseDto":
        return cls(
            id=note.id,
            credit_note_number=note.credit_note_number,
            order_type=note.order_type,
            customer_id=note.customer_id,
            supplier_id=note.supplier_id,
            party_name=party_name,
            sale_order_id=note.sale_order_id,
            purchase_order_id=note.purchase_order_id,
            related_order_number=related_order_number,
            settlement_mode=note.settlement_mode,
            restock_items=note.restock_items,
            total_amount=note.total_amount,
            applied_to_debt_amount=note.applied_to_debt_amount,
            cash_refund_amount=note.cash_refund_amount,
            unapplied_credit_amount=note.unapplied_credit_amount,
            reason=note.reason,
            created_at=note.created_at,
            lines=[
                CreditNoteLineResponseDto(
                    id=ln.id,
                    product_id=ln.product_id,
                    product_code=products_info.get(ln.product_id, ("?", "Producto"))[0],
                    product_name=products_info.get(ln.product_id, ("?", "Producto"))[1],
                    quantity=ln.quantity,
                    unit_amount=ln.unit_amount,
                    line_total=ln.line_total,
                )
                for ln in note.lines
            ],
        )


class ImportContactsFileDto(BaseModel):
    filename: str = Field(min_length=3, max_length=240)
    content_base64: str = Field(min_length=1)
    default_party_type: Literal["CUSTOMER", "SUPPLIER"] = "CUSTOMER"
    update_existing: bool = True


class ImportContactsResultDto(BaseModel):
    customers_created: int
    customers_updated: int
    suppliers_created: int
    suppliers_updated: int
    skipped_count: int
    warnings: list[str]

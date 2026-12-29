"""Entidades de Dominio para Devoluciones y Notas de Crédito de Venta y Compra (#50)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import CreditSettlementMode, OrderType
from app.domain.exceptions import BusinessRuleViolationError


@dataclass
class CreditNoteLine:
    """Renglón de producto devuelto o bonificado en una Nota de Crédito."""

    product_id: UUID
    quantity: int
    unit_amount: Decimal
    unit_cost_snapshot: Decimal = Decimal("0.00")
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise BusinessRuleViolationError(
                "La cantidad devuelta de cada producto debe ser mayor a cero."
            )
        self.unit_amount = quantize_money(Decimal(self.unit_amount))
        if self.unit_amount <= Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El importe unitario de la devolución debe ser mayor a cero."
            )
        self.unit_cost_snapshot = quantize_money(Decimal(self.unit_cost_snapshot))
        if self.unit_cost_snapshot < Decimal("0.00"):
            raise BusinessRuleViolationError("El costo histórico no puede ser negativo.")

    @property
    def line_total(self) -> Decimal:
        return quantize_money(self.unit_amount * Decimal(self.quantity))


@dataclass
class CreditNote:
    """Nota de Crédito / Devolución de cliente (SALE) o a proveedor (PURCHASE)."""

    order_type: OrderType
    lines: list[CreditNoteLine]
    created_by_id: UUID
    credit_note_number: str = ""
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    sale_order_id: UUID | None = None
    purchase_order_id: UUID | None = None
    settlement_mode: CreditSettlementMode = CreditSettlementMode.ACCOUNT_CREDIT
    restock_items: bool = True
    applied_to_debt_amount: Decimal = Decimal("0.00")
    cash_refund_amount: Decimal = Decimal("0.00")
    cash_account_id: UUID | None = None
    reason: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not self.lines:
            raise BusinessRuleViolationError(
                "Una nota de crédito debe incluir al menos un producto devuelto."
            )
        if self.order_type == OrderType.SALE:
            if self.customer_id is None:
                raise BusinessRuleViolationError(
                    "Una nota de crédito de venta requiere seleccionar un cliente."
                )
            if self.supplier_id is not None or self.purchase_order_id is not None:
                raise BusinessRuleViolationError(
                    "Una nota de crédito de venta no puede vincularse a un proveedor."
                )
        else:
            if self.supplier_id is None:
                raise BusinessRuleViolationError(
                    "Una nota de crédito de compra requiere seleccionar un proveedor."
                )
            if self.customer_id is not None or self.sale_order_id is not None:
                raise BusinessRuleViolationError(
                    "Una nota de crédito de compra no puede vincularse a un cliente."
                )

        self.applied_to_debt_amount = quantize_money(Decimal(self.applied_to_debt_amount))
        self.cash_refund_amount = quantize_money(Decimal(self.cash_refund_amount))
        if (
            self.applied_to_debt_amount < Decimal("0.00")
            or self.cash_refund_amount < Decimal("0.00")
        ):
            raise BusinessRuleViolationError(
                "Los importes aplicados o reembolsados no pueden ser negativos."
            )
        settled_sum = quantize_money(
            self.applied_to_debt_amount + self.cash_refund_amount
        )
        if settled_sum > self.total_amount:
            raise BusinessRuleViolationError(
                "La suma imputada y reembolsada no puede superar el total de la nota de crédito."
            )
        if (
            self.settlement_mode == CreditSettlementMode.CASH_REFUND
            and self.cash_account_id is None
        ):
            raise BusinessRuleViolationError(
                "Para reembolsar por caja debe seleccionarse una cuenta o caja."
            )

        self.credit_note_number = self.credit_note_number.strip()
        if self.reason is not None:
            self.reason = self.reason.strip()[:255] or None

    @property
    def total_amount(self) -> Decimal:
        total = sum((line.line_total for line in self.lines), Decimal("0.00"))
        return quantize_money(total)

    @property
    def unapplied_credit_amount(self) -> Decimal:
        settled = quantize_money(self.applied_to_debt_amount + self.cash_refund_amount)
        return quantize_money(self.total_amount - settled)

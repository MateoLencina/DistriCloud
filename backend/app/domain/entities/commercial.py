"""Entidades de Dominio para Listas de Precios (Pricelists) y Agenda Operativa (#60)."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money, round_commercial_sale_price
from app.domain.enums import AgendaItemKind, AgendaUrgencyStatus
from app.domain.exceptions import BusinessRuleViolationError


@dataclass
class PriceList:
    """Lista de precios con ajuste porcentual sobre el precio base del catálogo (#60)."""

    name: str
    adjustment_percent: Decimal = Decimal("0.00")
    round_commercial: bool = True
    is_active: bool = True
    notes: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._apply_and_validate(
            name=self.name,
            adjustment_percent=self.adjustment_percent,
            round_commercial=self.round_commercial,
            is_active=self.is_active,
            notes=self.notes,
        )

    def update_details(
        self,
        *,
        name: str,
        adjustment_percent: Decimal,
        round_commercial: bool = True,
        is_active: bool = True,
        notes: str | None = None,
    ) -> None:
        self._apply_and_validate(
            name=name,
            adjustment_percent=adjustment_percent,
            round_commercial=round_commercial,
            is_active=is_active,
            notes=notes,
        )

    def compute_unit_price(self, base_sale_price: Decimal) -> Decimal:
        """Calcula el precio unitario sugerido aplicando el % de la lista sobre el precio base."""
        base = quantize_money(Decimal(base_sale_price))
        if base <= Decimal("0.00") or self.adjustment_percent == Decimal("0.00"):
            return max(Decimal("0.00"), base)

        multiplier = Decimal("1") + (self.adjustment_percent / Decimal("100"))
        adjusted = quantize_money(base * multiplier)
        if adjusted <= Decimal("0.00"):
            return Decimal("0.00")
        if self.round_commercial:
            return round_commercial_sale_price(adjusted)
        return adjusted

    def _apply_and_validate(
        self,
        *,
        name: str,
        adjustment_percent: Decimal,
        round_commercial: bool,
        is_active: bool,
        notes: str | None,
    ) -> None:
        clean_name = name.strip()
        if len(clean_name) < 2:
            raise BusinessRuleViolationError(
                "El nombre de la lista de precios debe tener al menos 2 caracteres."
            )
        pct = quantize_money(Decimal(adjustment_percent))
        if pct <= Decimal("-100.00") or pct > Decimal("1000.00"):
            raise BusinessRuleViolationError(
                "El porcentaje de ajuste de la lista debe estar entre -99.99% y +1000%."
            )

        self.name = clean_name[:100]
        self.adjustment_percent = pct
        self.round_commercial = bool(round_commercial)
        self.is_active = bool(is_active)
        self.notes = notes.strip()[:240] if notes and notes.strip() else None


@dataclass
class AgendaItem:
    """Vencimiento, cheque, cobranza pactada, impuesto o tarea operativa (#60)."""

    title: str
    kind: AgendaItemKind
    due_date: date
    created_by_id: UUID
    amount: Decimal | None = None
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    notes: str | None = None
    is_completed: bool = False
    completed_at: datetime | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._apply_and_validate(
            title=self.title,
            kind=self.kind,
            due_date=self.due_date,
            amount=self.amount,
            customer_id=self.customer_id,
            supplier_id=self.supplier_id,
            notes=self.notes,
        )

    def update_details(
        self,
        *,
        title: str,
        kind: AgendaItemKind,
        due_date: date,
        amount: Decimal | None = None,
        customer_id: UUID | None = None,
        supplier_id: UUID | None = None,
        notes: str | None = None,
    ) -> None:
        self._apply_and_validate(
            title=title,
            kind=kind,
            due_date=due_date,
            amount=amount,
            customer_id=customer_id,
            supplier_id=supplier_id,
            notes=notes,
        )

    def set_completed(self, completed: bool) -> None:
        self.is_completed = bool(completed)
        self.completed_at = datetime.now(UTC) if self.is_completed else None

    def urgency_status(self, reference_day: date) -> AgendaUrgencyStatus:
        if self.is_completed:
            return AgendaUrgencyStatus.COMPLETED
        if self.due_date < reference_day:
            return AgendaUrgencyStatus.OVERDUE
        if self.due_date == reference_day:
            return AgendaUrgencyStatus.TODAY
        if self.due_date <= reference_day + timedelta(days=7):
            return AgendaUrgencyStatus.UPCOMING
        return AgendaUrgencyStatus.FUTURE

    def _apply_and_validate(
        self,
        *,
        title: str,
        kind: AgendaItemKind,
        due_date: date,
        amount: Decimal | None,
        customer_id: UUID | None,
        supplier_id: UUID | None,
        notes: str | None,
    ) -> None:
        clean_title = title.strip()
        if len(clean_title) < 2:
            raise BusinessRuleViolationError(
                "El título del recordatorio o vencimiento debe tener al menos 2 caracteres."
            )
        if customer_id is not None and supplier_id is not None:
            raise BusinessRuleViolationError(
                "Un ítem de agenda puede vincularse a un cliente o a un proveedor, no a ambos."
            )

        clean_amount: Decimal | None = None
        if amount is not None:
            clean_amount = quantize_money(Decimal(amount))
            if clean_amount < Decimal("0.00"):
                raise BusinessRuleViolationError(
                    "El monto estimado del vencimiento no puede ser negativo."
                )

        self.title = clean_title[:160]
        self.kind = AgendaItemKind(kind)
        self.due_date = due_date
        self.amount = clean_amount
        self.customer_id = customer_id
        self.supplier_id = supplier_id
        self.notes = notes.strip()[:255] if notes and notes.strip() else None

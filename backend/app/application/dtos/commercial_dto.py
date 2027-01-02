"""DTOs para Listas de Precios, Mostrador Rápido (POS 1 clic) y Agenda Operativa (#60)."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.application.dtos.sales_dto import SaleOrderResponseDto
from app.domain.entities.commercial import AgendaItem, PriceList
from app.domain.enums import AgendaItemKind, AgendaUrgencyStatus


class CreatePriceListDto(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    adjustment_percent: Decimal = Field(ge=Decimal("-99.99"), le=Decimal("1000.00"))
    round_commercial: bool = True
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=240)


class UpdatePriceListDto(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    adjustment_percent: Decimal = Field(ge=Decimal("-99.99"), le=Decimal("1000.00"))
    round_commercial: bool = True
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=240)


class PriceListResponseDto(BaseModel):
    id: UUID
    name: str
    adjustment_percent: Decimal
    round_commercial: bool
    is_active: bool
    notes: str | None
    assigned_customers_count: int = 0
    created_at: datetime

    @classmethod
    def from_entity(
        cls,
        entity: PriceList,
        assigned_customers_count: int = 0,
    ) -> "PriceListResponseDto":
        return cls(
            id=entity.id,
            name=entity.name,
            adjustment_percent=entity.adjustment_percent,
            round_commercial=entity.round_commercial,
            is_active=entity.is_active,
            notes=entity.notes,
            assigned_customers_count=assigned_customers_count,
            created_at=entity.created_at,
        )


class PosCheckoutLineDto(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(ge=Decimal("0"))
    discount_percent: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))


class PosCheckoutRequestDto(BaseModel):
    customer_id: UUID | None = None
    lines: list[PosCheckoutLineDto] = Field(min_length=1)
    cash_account_id: UUID | None = None
    paid_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    tendered_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    global_discount_percent: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), le=Decimal("100")
    )
    global_discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    force_comprobante_x: bool = False
    notes: str | None = Field(default=None, max_length=255)


class PosCheckoutResponseDto(BaseModel):
    order: SaleOrderResponseDto
    collected_amount: Decimal
    tendered_amount: Decimal
    change_amount: Decimal
    cash_account_name: str | None


class CreateAgendaItemDto(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    kind: AgendaItemKind = AgendaItemKind.TASK
    due_date: date
    amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=255)


class UpdateAgendaItemDto(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    kind: AgendaItemKind = AgendaItemKind.TASK
    due_date: date
    amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=255)


class ToggleAgendaCompletedDto(BaseModel):
    is_completed: bool


class AgendaItemResponseDto(BaseModel):
    id: UUID
    title: str
    kind: AgendaItemKind
    due_date: date
    urgency: AgendaUrgencyStatus
    days_until_due: int
    amount: Decimal | None
    customer_id: UUID | None
    customer_name: str | None
    supplier_id: UUID | None
    supplier_name: str | None
    notes: str | None
    is_completed: bool
    completed_at: datetime | None
    created_at: datetime

    @classmethod
    def from_entity(
        cls,
        entity: AgendaItem,
        *,
        reference_day: date,
        customer_name: str | None = None,
        supplier_name: str | None = None,
    ) -> "AgendaItemResponseDto":
        return cls(
            id=entity.id,
            title=entity.title,
            kind=entity.kind,
            due_date=entity.due_date,
            urgency=entity.urgency_status(reference_day),
            days_until_due=(entity.due_date - reference_day).days,
            amount=entity.amount,
            customer_id=entity.customer_id,
            customer_name=customer_name,
            supplier_id=entity.supplier_id,
            supplier_name=supplier_name,
            notes=entity.notes,
            is_completed=entity.is_completed,
            completed_at=entity.completed_at,
            created_at=entity.created_at,
        )


class AgendaOverviewDto(BaseModel):
    reference_day: date
    overdue_count: int
    today_count: int
    upcoming_7d_count: int
    completed_count: int
    pending_total_amount: Decimal
    overdue_total_amount: Decimal
    items: list[AgendaItemResponseDto]

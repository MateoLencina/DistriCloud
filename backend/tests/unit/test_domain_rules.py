"""Pruebas unitarias de reglas puras de Dominio (RN-02, RN-04, RN-05)."""

from decimal import Decimal

import pytest

from app.domain.entities.catalog import round_commercial_sale_price
from app.domain.enums import OrderDeliveryStatus, OrderType, PaymentStatus
from app.domain.exceptions import BusinessRuleViolationError, InsufficientStockError


@pytest.mark.parametrize(
    ("suggested", "expected"),
    [
        (Decimal("714.00"), Decimal("700.00")),
        (Decimal("715.00"), Decimal("700.00")),
        (Decimal("716.00"), Decimal("750.00")),
        (Decimal("460.00"), Decimal("450.00")),
        (Decimal("6732.00"), Decimal("6750.00")),
        (Decimal("764.00"), Decimal("750.00")),
        (Decimal("765.00"), Decimal("800.00")),
        (Decimal("1366.00"), Decimal("1400.00")),
        (Decimal("1399.00"), Decimal("1400.00")),
        (Decimal("1000.00"), Decimal("1000.00")),
        (Decimal("1050.00"), Decimal("1050.00")),
        (Decimal("12.00"), Decimal("12.00")),
        (Decimal("0.00"), Decimal("0.00")),
    ],
)
def test_round_commercial_sale_price_to_00_or_50(
    suggested: Decimal, expected: Decimal
) -> None:
    assert round_commercial_sale_price(suggested) == expected


def test_order_type_distinguishes_purchase_and_sale_stock_impact() -> None:
    assert OrderType.PURCHASE.stock_multiplier == 1
    assert OrderType.SALE.stock_multiplier == -1


def test_order_delivery_status_transitions() -> None:
    assert OrderDeliveryStatus.DRAFT.can_transition_to(OrderDeliveryStatus.CONFIRMED) is True
    assert OrderDeliveryStatus.DRAFT.can_transition_to(OrderDeliveryStatus.DELIVERED) is True
    assert OrderDeliveryStatus.DRAFT.can_transition_to(OrderDeliveryStatus.CANCELLED) is True
    assert OrderDeliveryStatus.DRAFT.can_transition_to(OrderDeliveryStatus.DRAFT) is False
    assert OrderDeliveryStatus.CONFIRMED.can_transition_to(OrderDeliveryStatus.DELIVERED) is True
    assert OrderDeliveryStatus.CONFIRMED.can_transition_to(OrderDeliveryStatus.CANCELLED) is True
    assert OrderDeliveryStatus.CONFIRMED.can_transition_to(OrderDeliveryStatus.CONFIRMED) is False
    assert OrderDeliveryStatus.CONFIRMED.can_transition_to(OrderDeliveryStatus.DRAFT) is False
    assert OrderDeliveryStatus.DELIVERED.can_transition_to(OrderDeliveryStatus.CANCELLED) is False
    assert OrderDeliveryStatus.CANCELLED.can_transition_to(OrderDeliveryStatus.DELIVERED) is False


def test_payment_status_calculation_from_amounts() -> None:
    total = Decimal("15000.00")
    assert PaymentStatus.from_amounts(total, Decimal("0.00")) == PaymentStatus.PENDING
    assert PaymentStatus.from_amounts(total, Decimal("5000.50")) == PaymentStatus.PARTIAL
    assert PaymentStatus.from_amounts(total, Decimal("15000.00")) == PaymentStatus.PAID


@pytest.mark.parametrize(
    ("total", "paid"),
    [
        (Decimal("0"), Decimal("0")),
        (Decimal("-100"), Decimal("0")),
        (Decimal("1000"), Decimal("-1")),
        (Decimal("1000"), Decimal("1000.01")),
    ],
)
def test_payment_status_rejects_invalid_amounts(total: Decimal, paid: Decimal) -> None:
    with pytest.raises(BusinessRuleViolationError):
        PaymentStatus.from_amounts(total, paid)


def test_insufficient_stock_error_formats_clear_message() -> None:
    err = InsufficientStockError("Alfajor Triple", requested=24, available=10)
    assert err.product_name == "Alfajor Triple"
    assert "solicitado 24, disponible 10" in str(err)

"""Enumeraciones y reglas de estado nucleares del Dominio de DistriCloud."""

from decimal import Decimal
from enum import StrEnum

from app.domain.exceptions import BusinessRuleViolationError


class UserRole(StrEnum):
    """Roles de usuario dentro de la distribuidora."""

    ADMIN = "ADMIN"
    PARTNER = "PARTNER"


class OrderType(StrEnum):
    """Distinción explícita entre Pedidos de Compra (Proveedores) y Pedidos de Venta (Clientes)."""

    PURCHASE = "PURCHASE"
    SALE = "SALE"

    @property
    def stock_multiplier(self) -> int:
        """Al entregarse, una Compra suma stock (+1) y una Venta descuenta stock (-1)."""
        return 1 if self == OrderType.PURCHASE else -1


class OrderDeliveryStatus(StrEnum):
    """Ciclo de entrega estilo Odoo compartido por Compras y Ventas (RN-02)."""

    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"

    def can_transition_to(self, target: "OrderDeliveryStatus") -> bool:
        """Valida transiciones: DRAFT -> CONFIRMED/DELIVERED/CANCELLED; CONFIRMED -> DELIVERED/CANCELLED."""  # noqa: E501
        if self == OrderDeliveryStatus.DRAFT:
            return target in (
                OrderDeliveryStatus.CONFIRMED,
                OrderDeliveryStatus.DELIVERED,
                OrderDeliveryStatus.CANCELLED,
            )
        if self == OrderDeliveryStatus.CONFIRMED:
            return target in (OrderDeliveryStatus.DELIVERED, OrderDeliveryStatus.CANCELLED)
        return False


class PaymentStatus(StrEnum):
    """Estado de pago/cobro independiente de la entrega (RN-02)."""

    PENDING = "PENDING"
    PARTIAL = "PARTIAL"
    PAID = "PAID"

    @classmethod
    def from_amounts(cls, total_amount: Decimal, paid_amount: Decimal) -> "PaymentStatus":
        """Calcula el estado de pago validando integridad monetaria exacta (RN-04)."""
        if total_amount <= Decimal("0"):
            raise BusinessRuleViolationError("El monto total del pedido debe ser mayor a cero.")
        if paid_amount < Decimal("0"):
            raise BusinessRuleViolationError("El monto pagado no puede ser negativo.")
        if paid_amount > total_amount:
            raise BusinessRuleViolationError(
                "El monto pagado no puede superar el total del pedido."
            )
        if paid_amount == Decimal("0"):
            return cls.PENDING
        if paid_amount < total_amount:
            return cls.PARTIAL
        return cls.PAID


class StockMovementType(StrEnum):
    """Tipos auditables de movimiento en el Kardex de stock (RN-03)."""

    PURCHASE_DELIVERY = "PURCHASE_DELIVERY"
    SALE_DELIVERY = "SALE_DELIVERY"
    SALE_RETURN = "SALE_RETURN"
    PURCHASE_RETURN = "PURCHASE_RETURN"
    MANUAL_ADJUSTMENT = "MANUAL_ADJUSTMENT"


class CashAccountType(StrEnum):
    """Modalidades universales de guarda y operación de dinero estilo Odoo Journals (#52)."""

    CASH = "CASH"
    DIGITAL_WALLET = "DIGITAL_WALLET"
    BANK_ACCOUNT = "BANK_ACCOUNT"
    CHECKS = "CHECKS"
    CARD_POS = "CARD_POS"
    SAVINGS_RESERVE = "SAVINGS_RESERVE"
    CRYPTO = "CRYPTO"
    OTHER = "OTHER"

    @classmethod
    def _missing_(cls, value: object) -> "CashAccountType | None":
        if value == "BANK_TRANSFER":
            return cls.BANK_ACCOUNT
        return None


class CashMovementType(StrEnum):
    """Tipos de movimientos monetarios auditables en Caja (RN-04)."""

    MANUAL_INCOME = "MANUAL_INCOME"
    CUSTOMER_PAYMENT = "CUSTOMER_PAYMENT"
    SUPPLIER_PAYMENT = "SUPPLIER_PAYMENT"
    CUSTOMER_REFUND = "CUSTOMER_REFUND"
    SUPPLIER_REFUND = "SUPPLIER_REFUND"
    OPERATING_EXPENSE = "OPERATING_EXPENSE"
    INTERNAL_TRANSFER_IN = "INTERNAL_TRANSFER_IN"
    INTERNAL_TRANSFER_OUT = "INTERNAL_TRANSFER_OUT"

    @property
    def is_inflow(self) -> bool:
        """Indica si el movimiento suma saldo (+True) o resta saldo (-False) en la cuenta."""
        return self in (
            CashMovementType.MANUAL_INCOME,
            CashMovementType.CUSTOMER_PAYMENT,
            CashMovementType.SUPPLIER_REFUND,
            CashMovementType.INTERNAL_TRANSFER_IN,
        )


class CreditSettlementMode(StrEnum):
    """Modo de liquidación financiera de una Devolución / Nota de Crédito (#50)."""

    ACCOUNT_CREDIT = "ACCOUNT_CREDIT"
    CASH_REFUND = "CASH_REFUND"


class TaxCondition(StrEnum):
    """Condición frente al IVA según normativa argentina (ARCA / ex-AFIP)."""

    CONSUMIDOR_FINAL = "CONSUMIDOR_FINAL"
    MONOTRIBUTO = "MONOTRIBUTO"
    RESPONSABLE_INSCRIPTO = "RESPONSABLE_INSCRIPTO"
    EXENTO = "EXENTO"

    @property
    def arca_receptor_id(self) -> int:
        """Código oficial CondicionIVAReceptorId requerido por WSFEv1 (RG 5616 ARCA)."""
        mapping = {
            TaxCondition.RESPONSABLE_INSCRIPTO: 1,
            TaxCondition.EXENTO: 4,
            TaxCondition.CONSUMIDOR_FINAL: 5,
            TaxCondition.MONOTRIBUTO: 6,
        }
        return mapping[self]


class ArcaEnvironment(StrEnum):
    """Modo de conexión electrónica con ARCA (100% opcional: DISABLED por defecto)."""

    DISABLED = "DISABLED"
    SIMULATION = "SIMULATION"
    HOMOLOGATION = "HOMOLOGATION"
    PRODUCTION = "PRODUCTION"


class PromotionType(StrEnum):
    """Tipos de promociones y ofertas comerciales para distribuidora (#44)."""

    TEMPORARY_PRICE = "TEMPORARY_PRICE"
    BULK_PRICE = "BULK_PRICE"
    BUY_X_PAY_Y = "BUY_X_PAY_Y"
    CATEGORY_DISCOUNT = "CATEGORY_DISCOUNT"
    ORDER_THRESHOLD_DISCOUNT = "ORDER_THRESHOLD_DISCOUNT"


class PromotionStatus(StrEnum):
    """Estado de vigencia calculado automáticamente según fechas e interruptor activo."""

    ACTIVE = "ACTIVE"
    SCHEDULED = "SCHEDULED"
    EXPIRED = "EXPIRED"
    PAUSED = "PAUSED"


class MassPriceUpdateTarget(StrEnum):
    """Destino de actualización porcentual masiva de precios y costos en catálogo (#60)."""

    SALE_PRICE = "SALE_PRICE"
    COST_1_AND_SALE = "COST_1_AND_SALE"
    COST_2 = "COST_2"


class AgendaItemKind(StrEnum):
    """Categorías operativas de vencimientos, cheques y tareas en la Agenda (#60)."""

    COLLECTION = "COLLECTION"
    SUPPLIER_DUE = "SUPPLIER_DUE"
    CHECK = "CHECK"
    TAX_SERVICE = "TAX_SERVICE"
    TASK = "TASK"


class AgendaUrgencyStatus(StrEnum):
    """Semáforo automático de urgencia calculado sobre la fecha local Argentina (#60)."""

    OVERDUE = "OVERDUE"
    TODAY = "TODAY"
    UPCOMING = "UPCOMING"
    FUTURE = "FUTURE"
    COMPLETED = "COMPLETED"


class ArgentineInvoiceType(StrEnum):
    """Tipos de comprobantes comerciales y fiscales argentinos (RG 1415 ARCA)."""

    COMPROBANTE_X = "X"
    FACTURA_A = "FACTURA_A"
    FACTURA_B = "FACTURA_B"
    FACTURA_C = "FACTURA_C"

    @property
    def arca_cbte_tipo(self) -> int | None:
        """Código numérico oficial de comprobante en WSFEv1 (1=A, 6=B, 11=C)."""
        mapping = {
            ArgentineInvoiceType.FACTURA_A: 1,
            ArgentineInvoiceType.FACTURA_B: 6,
            ArgentineInvoiceType.FACTURA_C: 11,
        }
        return mapping.get(self)

    @classmethod
    def resolve(
        cls,
        is_fiscal_enabled: bool,
        issuer_condition: TaxCondition | None,
        receiver_condition: TaxCondition | None,
    ) -> "ArgentineInvoiceType":
        """Determina automáticamente la letra del comprobante (X si fiscal está desactivado)."""
        if not is_fiscal_enabled or issuer_condition is None:
            return cls.COMPROBANTE_X
        if issuer_condition in (TaxCondition.MONOTRIBUTO, TaxCondition.EXENTO):
            return cls.FACTURA_C
        if issuer_condition == TaxCondition.RESPONSABLE_INSCRIPTO:
            if receiver_condition in (
                TaxCondition.RESPONSABLE_INSCRIPTO,
                TaxCondition.MONOTRIBUTO,
            ):
                return cls.FACTURA_A
            return cls.FACTURA_B
        return cls.COMPROBANTE_X

"""Excepciones puras de la capa de Dominio (sin dependencia de HTTP ni base de datos)."""


class DomainError(Exception):
    """Error base del dominio de negocio."""


class AuthenticationError(DomainError):
    """Se lanza ante credenciales inválidas, token expirado o usuario inactivo (RF-01)."""


class AuthorizationError(DomainError):
    """Se lanza cuando un usuario autenticado no posee permisos suficientes para la acción."""


class NotFoundError(DomainError):
    """Se lanza cuando una entidad buscada por identificador no existe."""


class BusinessRuleViolationError(DomainError):
    """Se lanza cuando una operación viola una Regla de Negocio (RN-xx)."""


class DuplicateEntityError(BusinessRuleViolationError):
    """Se lanza al intentar registrar una entidad con un identificador único ya existente."""


class InsufficientStockError(BusinessRuleViolationError):
    """Se lanza cuando una salida o ajuste dejaría el stock disponible en negativo (RN-05)."""

    def __init__(self, product_name: str, requested: int, available: int) -> None:
        self.product_name = product_name
        self.requested = requested
        self.available = available
        super().__init__(
            f"Stock insuficiente para '{product_name}': "
            f"solicitado {requested}, disponible {available}."
        )


class InsufficientFundsError(BusinessRuleViolationError):
    """Se lanza cuando un gasto, pago o transferencia supera el saldo disponible en la caja."""

    def __init__(self, account_name: str, requested: object, available: object) -> None:
        self.account_name = account_name
        self.requested = requested
        self.available = available
        super().__init__(
            f"Saldo insuficiente en '{account_name}': "
            f"solicitado ${requested}, disponible ${available}."
        )

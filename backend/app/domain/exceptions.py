"""Excepciones puras de la capa de Dominio (sin dependencia de HTTP ni base de datos)."""


class DomainError(Exception):
    """Error base del dominio de negocio."""


class AuthenticationError(DomainError):
    """Se lanza ante credenciales inválidas, token expirado o usuario inactivo (RF-01)."""


class AuthorizationError(DomainError):
    """Se lanza cuando un usuario autenticado no posee permisos suficientes para la acción."""


class BusinessRuleViolationError(DomainError):
    """Se lanza cuando una operación viola una Regla de Negocio (RN-xx)."""


class DuplicateEntityError(BusinessRuleViolationError):
    """Se lanza al intentar registrar una entidad con un identificador único ya existente."""


class InsufficientStockError(BusinessRuleViolationError):
    """Se lanza cuando la entrega de un pedido de venta supera el stock disponible (RN-05)."""

    def __init__(self, product_name: str, requested: int, available: int) -> None:
        self.product_name = product_name
        self.requested = requested
        self.available = available
        super().__init__(
            f"Stock insuficiente para '{product_name}': "
            f"solicitado {requested}, disponible {available}."
        )

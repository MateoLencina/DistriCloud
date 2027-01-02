"""Inyección de dependencias compartidas para la capa HTTP (FastAPI)."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.application.services.account_service import AccountService
from app.application.services.auth_service import AuthService
from app.application.services.cash_service import CashService
from app.application.services.catalog_service import CatalogService
from app.application.services.commercial_service import CommercialService
from app.application.services.dashboard_service import DashboardService
from app.application.services.fiscal_service import FiscalService
from app.application.services.logistics_service import LogisticsService
from app.application.services.promotion_service import PromotionService
from app.application.services.purchase_service import PurchaseService
from app.application.services.reports_service import ReportsService
from app.application.services.sales_service import SalesService
from app.application.services.settings_service import SettingsService
from app.core.config import Settings, get_settings
from app.domain.entities.user import User
from app.domain.exceptions import AuthenticationError
from app.infrastructure.arca.arca_wsfe_gateway import ArcaWsfeGateway
from app.infrastructure.db.session import get_db_session
from app.infrastructure.repositories.sqlalchemy_account_repository import (
    SqlAlchemyCreditNoteRepository,
)
from app.infrastructure.repositories.sqlalchemy_cash_repository import (
    SqlAlchemyCashAccountRepository,
    SqlAlchemyCashMovementRepository,
    SqlAlchemyExpenseCategoryRepository,
)
from app.infrastructure.repositories.sqlalchemy_catalog_repository import (
    SqlAlchemyCategoryRepository,
    SqlAlchemyProductRepository,
    SqlAlchemyStockMovementRepository,
)
from app.infrastructure.repositories.sqlalchemy_commercial_repository import (
    SqlAlchemyAgendaItemRepository,
    SqlAlchemyPriceListRepository,
)
from app.infrastructure.repositories.sqlalchemy_fiscal_repository import (
    SqlAlchemyFiscalProfileRepository,
)
from app.infrastructure.repositories.sqlalchemy_promotion_repository import (
    SqlAlchemyPromotionRepository,
)
from app.infrastructure.repositories.sqlalchemy_purchase_repository import (
    SqlAlchemyPurchaseOrderRepository,
    SqlAlchemySupplierRepository,
)
from app.infrastructure.repositories.sqlalchemy_sales_repository import (
    SqlAlchemyCustomerRepository,
    SqlAlchemySaleOrderRepository,
)
from app.infrastructure.repositories.sqlalchemy_settings_repository import (
    SqlAlchemySystemSettingsRepository,
)
from app.infrastructure.repositories.sqlalchemy_user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from app.infrastructure.security.jwt_token_provider import JwtTokenProvider

bearer_scheme = HTTPBearer(auto_error=False)

SettingsDep = Annotated[Settings, Depends(get_settings)]
DbSessionDep = Annotated[Session, Depends(get_db_session)]
BearerCredentialsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_auth_service(session: DbSessionDep, settings: SettingsDep) -> AuthService:
    """Construye AuthService inyectando las implementaciones concretas de infraestructura."""
    return AuthService(
        user_repo=SqlAlchemyUserRepository(session),
        password_hasher=Argon2PasswordHasher(),
        token_provider=JwtTokenProvider(
            secret_key=settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
            expire_minutes=settings.jwt_expire_minutes,
        ),
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_current_user(
    credentials: BearerCredentialsDep,
    auth_service: AuthServiceDep,
) -> User:
    """Extrae y valida el usuario autenticado a partir del encabezado Authorization: Bearer."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Se requiere iniciar sesión para acceder a este recurso.")
    return auth_service.get_current_user(credentials.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_catalog_service(session: DbSessionDep) -> CatalogService:
    """Construye CatalogService compartiendo la misma sesión transaccional SQLAlchemy."""
    return CatalogService(
        category_repo=SqlAlchemyCategoryRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        stock_movement_repo=SqlAlchemyStockMovementRepository(session),
    )


CatalogServiceDep = Annotated[CatalogService, Depends(get_catalog_service)]


def get_cash_service(session: DbSessionDep) -> CashService:
    """Construye CashService compartiendo la misma sesión transaccional SQLAlchemy."""
    return CashService(
        account_repo=SqlAlchemyCashAccountRepository(session),
        expense_category_repo=SqlAlchemyExpenseCategoryRepository(session),
        movement_repo=SqlAlchemyCashMovementRepository(session),
        purchase_order_repo=SqlAlchemyPurchaseOrderRepository(session),
    )


CashServiceDep = Annotated[CashService, Depends(get_cash_service)]


def get_purchase_service(session: DbSessionDep) -> PurchaseService:
    """Construye PurchaseService unificando Stock, Cajas y Gastos en la misma sesión."""
    return PurchaseService(
        supplier_repo=SqlAlchemySupplierRepository(session),
        order_repo=SqlAlchemyPurchaseOrderRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        stock_movement_repo=SqlAlchemyStockMovementRepository(session),
        cash_account_repo=SqlAlchemyCashAccountRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
        expense_category_repo=SqlAlchemyExpenseCategoryRepository(session),
        settings_repo=SqlAlchemySystemSettingsRepository(session),
    )


PurchaseServiceDep = Annotated[PurchaseService, Depends(get_purchase_service)]


def get_sales_service(session: DbSessionDep) -> SalesService:
    """Construye SalesService unificando Clientes, Stock, Cajas, Perfil Fiscal y ARCA."""
    return SalesService(
        customer_repo=SqlAlchemyCustomerRepository(session),
        order_repo=SqlAlchemySaleOrderRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        stock_movement_repo=SqlAlchemyStockMovementRepository(session),
        cash_account_repo=SqlAlchemyCashAccountRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
        fiscal_repo=SqlAlchemyFiscalProfileRepository(session),
        arca_gateway=ArcaWsfeGateway(),
        settings_repo=SqlAlchemySystemSettingsRepository(session),
        price_list_repo=SqlAlchemyPriceListRepository(session),
    )


SalesServiceDep = Annotated[SalesService, Depends(get_sales_service)]


def get_fiscal_service(session: DbSessionDep) -> FiscalService:
    """Construye FiscalService con soporte criptográfico CSR y WSAA ARCA."""
    return FiscalService(
        repo=SqlAlchemyFiscalProfileRepository(session),
        arca_gateway=ArcaWsfeGateway(),
    )


FiscalServiceDep = Annotated[FiscalService, Depends(get_fiscal_service)]


def get_reports_service(session: DbSessionDep) -> ReportsService:
    """Construye ReportsService leyendo sobre la sesión SQLAlchemy actual."""
    return ReportsService(
        product_repo=SqlAlchemyProductRepository(session),
        customer_repo=SqlAlchemyCustomerRepository(session),
        sale_order_repo=SqlAlchemySaleOrderRepository(session),
        supplier_repo=SqlAlchemySupplierRepository(session),
        purchase_order_repo=SqlAlchemyPurchaseOrderRepository(session),
        cash_account_repo=SqlAlchemyCashAccountRepository(session),
        expense_category_repo=SqlAlchemyExpenseCategoryRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
        settings_repo=SqlAlchemySystemSettingsRepository(session),
    )


ReportsServiceDep = Annotated[ReportsService, Depends(get_reports_service)]


def get_settings_service(session: DbSessionDep) -> SettingsService:
    """Construye SettingsService para Ajustes, Respaldos (.zip) y Auditoría."""
    return SettingsService(
        settings_repo=SqlAlchemySystemSettingsRepository(session),
        user_repo=SqlAlchemyUserRepository(session),
        category_repo=SqlAlchemyCategoryRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        customer_repo=SqlAlchemyCustomerRepository(session),
        sale_order_repo=SqlAlchemySaleOrderRepository(session),
        supplier_repo=SqlAlchemySupplierRepository(session),
        purchase_order_repo=SqlAlchemyPurchaseOrderRepository(session),
        cash_account_repo=SqlAlchemyCashAccountRepository(session),
        expense_category_repo=SqlAlchemyExpenseCategoryRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
    )


SettingsServiceDep = Annotated[SettingsService, Depends(get_settings_service)]


def get_promotion_service(session: DbSessionDep) -> PromotionService:
    """Construye PromotionService conectado a productos y categorías en la misma sesión."""
    return PromotionService(
        promotion_repo=SqlAlchemyPromotionRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        category_repo=SqlAlchemyCategoryRepository(session),
    )


PromotionServiceDep = Annotated[PromotionService, Depends(get_promotion_service)]


def get_dashboard_service(session: DbSessionDep) -> DashboardService:
    """Construye DashboardService consolidando métricas operativas en tiempo real (#48)."""
    return DashboardService(
        settings_repo=SqlAlchemySystemSettingsRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        customer_repo=SqlAlchemyCustomerRepository(session),
        sale_order_repo=SqlAlchemySaleOrderRepository(session),
        supplier_repo=SqlAlchemySupplierRepository(session),
        purchase_order_repo=SqlAlchemyPurchaseOrderRepository(session),
        cash_account_repo=SqlAlchemyCashAccountRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
        promotion_repo=SqlAlchemyPromotionRepository(session),
        agenda_repo=SqlAlchemyAgendaItemRepository(session),
    )


DashboardServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]


def get_account_service(session: DbSessionDep) -> AccountService:
    """Construye AccountService unificando Contactos, Extractos, FIFO y Notas de Crédito (#50)."""
    return AccountService(
        customer_repo=SqlAlchemyCustomerRepository(session),
        sale_order_repo=SqlAlchemySaleOrderRepository(session),
        supplier_repo=SqlAlchemySupplierRepository(session),
        purchase_order_repo=SqlAlchemyPurchaseOrderRepository(session),
        credit_note_repo=SqlAlchemyCreditNoteRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        stock_movement_repo=SqlAlchemyStockMovementRepository(session),
        cash_account_repo=SqlAlchemyCashAccountRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
        expense_category_repo=SqlAlchemyExpenseCategoryRepository(session),
        settings_repo=SqlAlchemySystemSettingsRepository(session),
    )


AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]


def get_logistics_service(session: DbSessionDep) -> LogisticsService:
    """Construye LogisticsService para Picking, Hojas de Ruta e Inventario Físico (#58)."""
    return LogisticsService(
        category_repo=SqlAlchemyCategoryRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        stock_movement_repo=SqlAlchemyStockMovementRepository(session),
        customer_repo=SqlAlchemyCustomerRepository(session),
        sale_order_repo=SqlAlchemySaleOrderRepository(session),
        credit_note_repo=SqlAlchemyCreditNoteRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
    )


LogisticsServiceDep = Annotated[LogisticsService, Depends(get_logistics_service)]


def get_commercial_service(session: DbSessionDep) -> CommercialService:
    """Construye CommercialService para Listas de Precios, Mostrador POS y Agenda (#60)."""
    return CommercialService(
        price_list_repo=SqlAlchemyPriceListRepository(session),
        agenda_repo=SqlAlchemyAgendaItemRepository(session),
        customer_repo=SqlAlchemyCustomerRepository(session),
        supplier_repo=SqlAlchemySupplierRepository(session),
        sale_order_repo=SqlAlchemySaleOrderRepository(session),
        product_repo=SqlAlchemyProductRepository(session),
        stock_movement_repo=SqlAlchemyStockMovementRepository(session),
        cash_account_repo=SqlAlchemyCashAccountRepository(session),
        cash_movement_repo=SqlAlchemyCashMovementRepository(session),
        fiscal_repo=SqlAlchemyFiscalProfileRepository(session),
        settings_repo=SqlAlchemySystemSettingsRepository(session),
    )


CommercialServiceDep = Annotated[CommercialService, Depends(get_commercial_service)]

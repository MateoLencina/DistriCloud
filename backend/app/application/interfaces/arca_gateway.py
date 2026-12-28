"""Contrato del adaptador de facturación electrónica con ARCA (WSAA + WSFEv1 + CSR)."""

from datetime import date, datetime
from typing import Protocol

from app.domain.entities.fiscal import FiscalProfile
from app.domain.entities.sales import Customer, SaleOrder


class ArcaGateway(Protocol):
    def generate_key_and_csr(self, cuit: str, business_name: str) -> tuple[str, str]: ...

    def validate_cert_and_key(self, certificate_pem: str, private_key_pem: str) -> str: ...

    def authenticate_wsaa(self, profile: FiscalProfile) -> tuple[str, str, datetime]: ...

    def authorize_sale_voucher(
        self,
        profile: FiscalProfile,
        order: SaleOrder,
        customer: Customer,
        next_local_number: int,
    ) -> tuple[str, date, int]: ...

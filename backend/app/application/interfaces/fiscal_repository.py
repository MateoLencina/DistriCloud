"""Contrato de persistencia para el Perfil Fiscal opcional del negocio (#23)."""

from typing import Protocol

from app.domain.entities.fiscal import FiscalProfile


class FiscalProfileRepository(Protocol):
    def get_singleton(self) -> FiscalProfile | None: ...

    def save(self, profile: FiscalProfile) -> FiscalProfile: ...

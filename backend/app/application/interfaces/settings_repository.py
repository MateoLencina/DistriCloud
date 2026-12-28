"""Contrato de persistencia para la configuración general del sistema (#38)."""

from typing import Protocol

from app.domain.entities.settings import SystemSettings


class SystemSettingsRepository(Protocol):
    def get_singleton(self) -> SystemSettings | None: ...

    def save(self, settings: SystemSettings) -> SystemSettings: ...

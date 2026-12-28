"""Servicio de Aplicación para Configuración Fiscal y certificados ARCA WSAA/WSFEv1 (#24)."""

from app.application.dtos.fiscal_dto import (
    ArcaConnectionTestResultDto,
    FiscalProfileResponseDto,
    GenerateCsrRequestDto,
    GenerateCsrResponseDto,
    UpdateFiscalProfileDto,
)
from app.application.interfaces.arca_gateway import ArcaGateway
from app.application.interfaces.fiscal_repository import FiscalProfileRepository
from app.domain.entities.fiscal import FiscalProfile, normalize_and_validate_tax_id
from app.domain.enums import ArcaEnvironment
from app.domain.exceptions import BusinessRuleViolationError


class FiscalService:
    """Gestiona el perfil fiscal opcional, generación de CSR y prueba de conexión WSAA ARCA."""

    def __init__(
        self,
        repo: FiscalProfileRepository,
        arca_gateway: ArcaGateway | None = None,
    ) -> None:
        self._repo = repo
        self._arca_gateway = arca_gateway

    def get_profile(self) -> FiscalProfileResponseDto:
        profile = self._require_or_init_profile()
        return FiscalProfileResponseDto.from_entity(profile)

    def update_profile(self, dto: UpdateFiscalProfileDto) -> FiscalProfileResponseDto:
        profile = self._require_or_init_profile()

        # Si se envían certificado y clave privada juntos, validar par criptográfico
        new_cert = (
            dto.certificate_pem.strip()
            if dto.certificate_pem and dto.certificate_pem.strip()
            else profile.certificate_pem
        )
        new_key = (
            dto.private_key_pem.strip()
            if dto.private_key_pem and dto.private_key_pem.strip()
            else profile.private_key_pem
        )
        if (
            not dto.clear_credentials
            and self._arca_gateway is not None
            and dto.certificate_pem
            and dto.certificate_pem.strip()
            and new_cert
            and new_key
        ):
            self._arca_gateway.validate_cert_and_key(new_cert, new_key)

        profile.update(
            is_fiscal_enabled=dto.is_fiscal_enabled,
            business_name=dto.business_name,
            cuit=dto.cuit,
            tax_condition=dto.tax_condition,
            point_of_sale=dto.point_of_sale,
            gross_income_number=dto.gross_income_number,
            fiscal_address=dto.fiscal_address,
            activity_start_date=dto.activity_start_date,
            arca_environment=dto.arca_environment,
            certificate_pem=dto.certificate_pem,
            private_key_pem=dto.private_key_pem,
            clear_credentials=dto.clear_credentials,
        )
        saved = self._repo.save(profile)
        return FiscalProfileResponseDto.from_entity(saved)

    def generate_csr(self, dto: GenerateCsrRequestDto) -> GenerateCsrResponseDto:
        if self._arca_gateway is None:
            raise BusinessRuleViolationError("El adaptador criptográfico ARCA no está disponible.")
        normalized_cuit = normalize_and_validate_tax_id(dto.cuit, strict_cuit_only=True)
        assert normalized_cuit is not None

        profile = self._require_or_init_profile()
        bname = (dto.business_name or profile.business_name or "DistriCloud").strip()
        key_pem, csr_pem = self._arca_gateway.generate_key_and_csr(normalized_cuit, bname)

        profile.update(
            is_fiscal_enabled=profile.is_fiscal_enabled,
            business_name=dto.business_name or profile.business_name,
            cuit=normalized_cuit,
            tax_condition=profile.tax_condition,
            point_of_sale=profile.point_of_sale,
            gross_income_number=profile.gross_income_number,
            fiscal_address=profile.fiscal_address,
            activity_start_date=profile.activity_start_date,
            arca_environment=profile.arca_environment,
            private_key_pem=key_pem,
        )
        self._repo.save(profile)
        digits = "".join(ch for ch in normalized_cuit if ch.isdigit())
        return GenerateCsrResponseDto(
            csr_pem=csr_pem,
            filename=f"pedido_arca_{digits}.csr",
            private_key_saved=True,
        )

    def test_arca_connection(self) -> ArcaConnectionTestResultDto:
        if self._arca_gateway is None:
            raise BusinessRuleViolationError("El adaptador ARCA no está disponible.")
        profile = self._require_or_init_profile()
        if profile.arca_environment == ArcaEnvironment.DISABLED:
            raise BusinessRuleViolationError(
                "Seleccioná primero Simulación, Homologación o Producción y guardá la configuración."  # noqa: E501
            )

        token, sign, expires_at = self._arca_gateway.authenticate_wsaa(profile)
        profile.cache_wsaa_ticket(token, sign, expires_at)
        self._repo.save(profile)

        msg = (
            "Conexión simulada activa: listo para emitir CAE y Código QR de prueba."
            if profile.arca_environment == ArcaEnvironment.SIMULATION
            else f"Autenticación WSAA exitosa en entorno {profile.arca_environment}."
        )
        return ArcaConnectionTestResultDto(
            ok=True,
            environment=profile.arca_environment,
            message=msg,
            token_expires_at=expires_at,
        )

    def _require_or_init_profile(self) -> FiscalProfile:
        profile = self._repo.get_singleton()
        if profile is None:
            profile = self._repo.save(FiscalProfile(is_fiscal_enabled=False))
        return profile

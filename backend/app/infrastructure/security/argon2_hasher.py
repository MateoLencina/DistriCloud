"""Implementación de hashing seguro de contraseñas usando Argon2id."""

from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()


class Argon2PasswordHasher:
    """Implementa el contrato PasswordHasher con Argon2id (estándar OWASP)."""

    def hash(self, plain_password: str) -> str:
        return _password_hash.hash(plain_password)

    def verify(self, plain_password: str, password_hash: str) -> bool:
        return _password_hash.verify(plain_password, password_hash)

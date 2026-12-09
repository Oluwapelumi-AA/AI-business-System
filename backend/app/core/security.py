"""Password hashing, opaque tokens and field encryption.

No custom cryptography: Argon2id via argon2-cffi, tokens from ``secrets``,
SHA-256 for storing high-entropy tokens, Fernet (AES-128-CBC + HMAC) for
encrypting small secrets at rest.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

# OWASP Password Storage Cheat Sheet: Argon2id, m=19 MiB, t=2, p=1 is the minimum;
# we use more memory.
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1, hash_len=32, salt_len=16)

# Pre-computed hash used to equalise timing when an account does not exist.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(32))

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 256


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> bytes:
    """Tokens are high-entropy, so a fast hash is appropriate (no salt needed)."""
    return hashlib.sha256(token.encode()).digest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def _fernet() -> Fernet:
    key = get_settings().data_encryption_key.get_secret_value()
    if not key:
        raise RuntimeError("APP_DATA_ENCRYPTION_KEY is not configured")
    return Fernet(key.encode())


def encrypt_secret(plaintext: str) -> bytes:
    return _fernet().encrypt(plaintext.encode())


def decrypt_secret(ciphertext: bytes) -> str:
    try:
        return _fernet().decrypt(ciphertext).decode()
    except InvalidToken as exc:  # pragma: no cover - indicates key rotation or tampering
        raise RuntimeError("Unable to decrypt secret") from exc

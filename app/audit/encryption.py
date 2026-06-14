from __future__ import annotations

import base64
import os

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.config import settings


def _derive_key() -> bytes:
    salt = (
        settings.pii_encryption_salt.encode()
        if settings.pii_encryption_salt
        else b"fuzzymatch-pii-salt"
    )
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=600_000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(settings.pii_encryption_key.encode()))
    return key


_cipher: Fernet | None = None


def _get_cipher() -> Fernet:
    global _cipher
    if _cipher is None:
        _cipher = Fernet(_derive_key())
    return _cipher


def encrypt_pii(plaintext: str) -> str:
    return _get_cipher().encrypt(plaintext.encode()).decode()


def decrypt_pii(ciphertext: str) -> str:
    return _get_cipher().decrypt(ciphertext.encode()).decode()

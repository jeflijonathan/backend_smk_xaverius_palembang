import base64
import hashlib
import hmac
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken
from config.env.env import env


def _get_raw_secret() -> bytes:
    configured = getattr(env, "ktpEncryptionKey", "") or ""
    if configured.strip():
        return configured.strip().encode("utf-8")
    return env.jwtSecret.encode("utf-8")


def _get_fernet() -> Fernet:
    digest = hashlib.sha256(_get_raw_secret()).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_sensitive(plaintext: Optional[str]) -> Optional[str]:
    if plaintext is None:
        return None
    cleaned = plaintext.strip()
    if not cleaned:
        return None
    return _get_fernet().encrypt(cleaned.encode("utf-8")).decode("utf-8")


def decrypt_sensitive(ciphertext: Optional[str]) -> Optional[str]:
    if not ciphertext:
        return None
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        return None


def encrypt_bytes(raw_bytes: bytes) -> bytes:
    return _get_fernet().encrypt(raw_bytes)


def decrypt_bytes(cipher_bytes: bytes) -> Optional[bytes]:
    if not cipher_bytes:
        return None
    try:
        return _get_fernet().decrypt(cipher_bytes)
    except (InvalidToken, Exception):
        return None


def hash_sensitive(plaintext: Optional[str]) -> Optional[str]:
    if plaintext is None:
        return None
    cleaned = plaintext.strip()
    if not cleaned:
        return None
    return hmac.new(_get_raw_secret(), cleaned.encode("utf-8"), hashlib.sha256).hexdigest()


def mask_ktp(ktp: Optional[str]) -> Optional[str]:
    if not ktp:
        return None
    cleaned = ktp.strip()
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    return f"{cleaned[:4]}{'*' * (len(cleaned) - 8)}{cleaned[-4:]}"

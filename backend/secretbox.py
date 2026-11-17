"""Encryption for restaurants' connected-account secrets (Square tokens, WiFi controller passwords...).

Secrets are stored as "enc:v1:<Fernet token>", encrypted with SECRETS_KEY, which lives only in the server's
settings file (deploy/.env). Keep a copy of it in a password manager: if it's lost, restaurants have to
reconnect their accounts.

- SECRETS_KEY may be any long random string (init-env.sh generates 64 hex characters); it's stretched to a
  Fernet key with SHA-256.
- Rotating: put the new key first and the old one after a comma (SECRETS_KEY=new,old). New writes use the new
  key; old values still open. Run scripts/encrypt_secrets.py to re-encrypt everything, then drop the old key.
- Locally, without SECRETS_KEY, a key derived from JWT_SECRET is used. Production refuses to start without it.
- Values without the prefix (saved before encryption was added) are read as they are, and encrypted on the
  next save or by scripts/encrypt_secrets.py.
"""
import base64
import hashlib
import os
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

PREFIX = "enc:v1:"


class SecretError(Exception):
    pass


def _fernet_key(raw: str) -> bytes:
    return base64.urlsafe_b64encode(hashlib.sha256(raw.strip().encode()).digest())


def _keys() -> list:
    configured = [k for k in os.environ.get("SECRETS_KEY", "").split(",") if k.strip()]
    if configured:
        return configured
    if os.environ.get("COOKIE_SECURE", "false").lower() == "true":  # production
        raise SecretError("SECRETS_KEY is not set")
    return ["dev-secretbox:" + os.environ.get("JWT_SECRET", "dev-secret")]


def _box() -> MultiFernet:
    return MultiFernet([Fernet(_fernet_key(k)) for k in _keys()])


def check_configured() -> None:
    """Called at startup so a production server without SECRETS_KEY fails loudly, not on first use."""
    _box()


def is_sealed(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def seal(value: Optional[str]) -> Optional[str]:
    """Encrypt a secret for storage. Empty values and already-encrypted values are returned unchanged."""
    if not value or is_sealed(value):
        return value
    return PREFIX + _box().encrypt(value.encode()).decode()


def unseal(value: Optional[str]) -> Optional[str]:
    """Decrypt a stored secret. Plain (older) values are returned as they are."""
    if not is_sealed(value):
        return value
    try:
        return _box().decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        raise SecretError("A saved secret can't be decrypted: SECRETS_KEY has changed. Re-enter it, or restore the old key.")


def reseal(value: Optional[str]) -> Optional[str]:
    """Re-encrypt with the current (first) key; encrypts plain values too."""
    if not value:
        return value
    return PREFIX + _box().encrypt(unseal(value).encode()).decode()

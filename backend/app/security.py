"""Field encryption and keyed hashes (kit primitives, keys from settings). Phone numbers of guests, donors and payout wallets are encrypted."""

from functools import lru_cache

from regisse_kit import crypto as kit

from app.config import get_settings


@lru_cache
def _cipher(key: str) -> kit.FieldCipher:
    return kit.FieldCipher(key)


@lru_cache
def _hasher(key: str) -> kit.KeyedHasher:
    return kit.KeyedHasher(key)


def encrypt(plaintext: str) -> bytes:
    return _cipher(get_settings().field_encryption_key).encrypt(plaintext)


def decrypt(blob: bytes) -> str:
    return _cipher(get_settings().field_encryption_key).decrypt(blob)


def phone_hash(e164: str) -> str:
    return _hasher(get_settings().hash_key).phone(e164)


def keyed_hash(value: str, purpose: str) -> str:
    return _hasher(get_settings().hash_key).hash(value, purpose)


def token_lookup(token: str) -> str:
    """Invitation tokens are looked up by their hash; the token itself is stored encrypted so the organizer can re-share the link."""
    return kit.token_hash(token)


def new_token() -> str:
    return kit.random_token(16)  # 128 bits, url-safe

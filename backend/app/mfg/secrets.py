"""Encrypt Dropbox refresh tokens. The key file lives outside the repository."""

from __future__ import annotations

import os
from base64 import urlsafe_b64decode

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings


class SecretError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.status_code = 503


def _decode_key(raw: bytes) -> bytes:
    text = raw.strip()
    if len(text) == 32:
        return text
    try:
        decoded = urlsafe_b64decode(text)
    except Exception as exc:
        raise SecretError("The encryption key file is not a 32-byte key") from exc
    if len(decoded) != 32:
        raise SecretError("The encryption key file is not a 32-byte key")
    return decoded


def load_key(path: str) -> bytes:
    target = (path or "").strip()
    if not target:
        raise SecretError("The encryption key file is not configured")
    try:
        raw = open(target, "rb").read()
    except OSError as exc:
        raise SecretError("The encryption key file is not readable") from exc
    return _decode_key(raw)


def token_key() -> bytes:
    return load_key(get_settings().mfg_token_key_file)


def encrypt_token(plaintext: str, key: bytes | None = None) -> tuple[bytes, bytes]:
    secret = key if key is not None else token_key()
    nonce = os.urandom(12)
    ciphertext = AESGCM(secret).encrypt(nonce, plaintext.encode("utf-8"), b"hoodoo-dropbox-refresh")
    return nonce, ciphertext


def decrypt_token(nonce: bytes, ciphertext: bytes, key: bytes | None = None) -> str:
    secret = key if key is not None else token_key()
    try:
        raw = AESGCM(secret).decrypt(nonce, ciphertext, b"hoodoo-dropbox-refresh")
    except Exception as exc:
        raise SecretError("The stored Dropbox token could not be opened") from exc
    return raw.decode("utf-8")


def redact(message: str, secrets: list[str]) -> str:
    text = message or ""
    for secret in secrets:
        if secret and len(secret) > 3:
            text = text.replace(secret, "[redacted]")
    lowered = text.lower()
    for marker in ("refresh_token", "access_token", "app_secret", "client_secret"):
        if marker in lowered:
            return "Dropbox request failed"
    return text[:300]

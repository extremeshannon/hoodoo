"""Encrypt backup archives with AES-256-GCM. The recovery key is not stored in Git or Dropbox."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"HOODOOBAK1\n"
CHUNK = 1024 * 1024


def encrypt_file(source: Path, dest: Path, key: bytes) -> str:
    cipher = AESGCM(key)
    hasher = hashlib.sha256()
    dest.parent.mkdir(parents=True, exist_ok=True)
    temporary = dest.with_suffix(dest.suffix + ".partial")
    try:
        with source.open("rb") as incoming, temporary.open("wb") as outgoing:
            outgoing.write(MAGIC)
            counter = 0
            while True:
                block = incoming.read(CHUNK)
                if not block:
                    break
                hasher.update(block)
                nonce = counter.to_bytes(12, "big")
                counter += 1
                encrypted = cipher.encrypt(nonce, block, MAGIC)
                outgoing.write(nonce)
                outgoing.write(len(encrypted).to_bytes(4, "big"))
                outgoing.write(encrypted)
        os.chmod(temporary, 0o600)
        os.replace(temporary, dest)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return hasher.hexdigest()


def decrypt_file(source: Path, dest: Path, key: bytes) -> str:
    cipher = AESGCM(key)
    hasher = hashlib.sha256()
    with source.open("rb") as incoming, dest.open("wb") as outgoing:
        magic = incoming.read(len(MAGIC))
        if magic != MAGIC:
            raise ValueError("Backup archive header is not recognized")
        while True:
            nonce = incoming.read(12)
            if not nonce:
                break
            if len(nonce) != 12:
                raise ValueError("Backup archive ended inside a block")
            length_raw = incoming.read(4)
            length = int.from_bytes(length_raw, "big")
            encrypted = incoming.read(length)
            block = cipher.decrypt(nonce, encrypted, MAGIC)
            hasher.update(block)
            outgoing.write(block)
    os.chmod(dest, 0o600)
    return hasher.hexdigest()

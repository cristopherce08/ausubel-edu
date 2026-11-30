"""Cifrado autenticado de textos pedagógicos sensibles."""
import json
from os import urandom
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException

from app.config import Settings


def _cipher(settings: Settings) -> AESGCM:
    try:
        key = settings.study_field_key.read_bytes()
        if len(key) != 32:
            raise ValueError
        return AESGCM(key)
    except (OSError, ValueError):
        raise HTTPException(503, "Protección de textos temporalmente no disponible") from None


def _aad(settings: Settings, purpose: str, resource: UUID | str) -> bytes:
    return f"ausubel:fields:v1:{settings.app_profile}:{purpose}:{resource}".encode()


def seal(settings: Settings, purpose: str, resource: UUID | str, value: dict) -> bytes:
    nonce = urandom(12)
    return nonce + _cipher(settings).encrypt(nonce, json.dumps(value, ensure_ascii=False).encode(), _aad(settings, purpose, resource))


def reveal(settings: Settings, purpose: str, resource: UUID | str, payload: bytes) -> dict:
    try:
        return json.loads(_cipher(settings).decrypt(payload[:12], payload[12:], _aad(settings, purpose, resource)))
    except (InvalidTag, ValueError):
        raise HTTPException(503, "No se pudo verificar la integridad del registro") from None

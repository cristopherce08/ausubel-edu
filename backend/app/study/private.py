"""Cifrado autenticado de textos pedagógicos sensibles con anillos versionados."""
from base64 import b64decode
import json
from os import urandom
from pathlib import Path
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException

from app.config import Settings

MAGIC_V2 = b"AK2\x00"
_CACHE: dict[Path, tuple[int, int, str, dict[str, AESGCM]]] = {}


def _load_keyring(path: Path) -> tuple[str, dict[str, AESGCM]]:
    try:
        stat = path.stat()
        cached = _CACHE.get(path)
        if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
            return cached[2], cached[3]
        raw = path.read_bytes()
        if len(raw) == 32:
            active, ciphers = "k1", {"k1": AESGCM(raw)}
        else:
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict) or data.get("version", 2) < 2:
                raise ValueError
            keys = data.get("keys")
            active = data.get("active")
            if not isinstance(keys, dict) or not isinstance(active, str) or active not in keys:
                raise ValueError
            ciphers = {}
            for kid, encoded in keys.items():
                if not isinstance(kid, str) or not 1 <= len(kid.encode("utf-8")) <= 64 or not isinstance(encoded, str):
                    raise ValueError
                decoded = b64decode(encoded, validate=True)
                if len(decoded) != 32:
                    raise ValueError
                ciphers[kid] = AESGCM(decoded)
        _CACHE[path] = (stat.st_mtime_ns, stat.st_size, active, ciphers)
        return active, ciphers
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise HTTPException(503, "Protección de textos temporalmente no disponible") from None


def _aad_v1(settings: Settings, purpose: str, resource: UUID | str) -> bytes:
    return f"ausubel:fields:v1:{settings.app_profile}:{purpose}:{resource}".encode()


def _aad_v2(settings: Settings, key_id: str, purpose: str, resource: UUID | str) -> bytes:
    return f"ausubel:fields:v2:{settings.app_profile}:{key_id}:{purpose}:{resource}".encode()


def seal(settings: Settings, purpose: str, resource: UUID | str, value: dict) -> bytes:
    active, ciphers = _load_keyring(settings.study_field_key)
    kid_bytes = active.encode("utf-8")
    nonce = urandom(12)
    ciphertext = ciphers[active].encrypt(
        nonce, json.dumps(value, ensure_ascii=False).encode(), _aad_v2(settings, active, purpose, resource),
    )
    return MAGIC_V2 + bytes([len(kid_bytes)]) + kid_bytes + nonce + ciphertext


def reveal(settings: Settings, purpose: str, resource: UUID | str, payload: bytes) -> dict:
    _, ciphers = _load_keyring(settings.study_field_key)
    try:
        if payload.startswith(MAGIC_V2):
            if len(payload) < 5:
                raise ValueError
            kid_len = payload[4]
            if not 1 <= kid_len <= 64 or len(payload) < 5 + kid_len + 12 + 16:
                raise ValueError
            kid = payload[5 : 5 + kid_len].decode("utf-8")
            cipher = ciphers.get(kid)
            if cipher is None:
                raise ValueError
            nonce = payload[5 + kid_len : 17 + kid_len]
            ciphertext = payload[17 + kid_len :]
            plain = cipher.decrypt(nonce, ciphertext, _aad_v2(settings, kid, purpose, resource))
            return json.loads(plain)
        cipher = ciphers.get("k1")
        if cipher is None or len(payload) < 28:
            raise ValueError
        return json.loads(cipher.decrypt(payload[:12], payload[12:], _aad_v1(settings, purpose, resource)))
    except (InvalidTag, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise HTTPException(503, "No se pudo verificar la integridad del registro") from None


def payload_key_id(payload: bytes) -> str:
    if payload.startswith(MAGIC_V2) and len(payload) >= 6:
        kid_len = payload[4]
        if 1 <= kid_len <= 64 and len(payload) >= 5 + kid_len + 28:
            return payload[5 : 5 + kid_len].decode("utf-8", errors="replace")
    return "legacy:k1"


def is_current_key(settings: Settings, payload: bytes) -> bool:
    active, _ = _load_keyring(settings.study_field_key)
    return payload.startswith(MAGIC_V2) and payload_key_id(payload) == active


def keyring_summary(path: Path) -> dict:
    active, ciphers = _load_keyring(path)
    return {"version": 2 if len(path.read_bytes()) != 32 else 1, "active": active, "key_ids": list(ciphers)}

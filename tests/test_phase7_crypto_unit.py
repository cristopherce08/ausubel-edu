"""Pruebas unitarias de anillo de claves AES-256-GCM y migración histórica idempotente."""
from base64 import b64encode
import json
from os import urandom
import os
from pathlib import Path
from secrets import token_bytes
import sys
from uuid import uuid4

os.environ.setdefault("POSTGRES_PASSWORD", "unit-test-only-padding-24chars")

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings
from app.db import Base
import app.academics.models  # noqa: F401
import app.auth.models  # noqa: F401
import app.curriculum.models  # noqa: F401
import app.planning.models  # noqa: F401
import app.research.models  # noqa: F401
import app.study.models  # noqa: F401
from app.platform.keys import rewrap_database
from app.study.private import _CACHE, is_current_key, payload_key_id, reveal, seal
from app.tutor.models import TutorTurn, TurnSource
from app.tutor.protection import protect_historical_conversations, seal_turn, turn_texts


def _bootstrap_sqlite(path: Path):
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE audit_events (id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT, actor_id TEXT, occurred_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE tutor_turns ("
            "id TEXT PRIMARY KEY, conversation_id TEXT, request_id TEXT, prompt_version TEXT,"
            "grade_subject_id TEXT, unit_id TEXT, topic_id TEXT, mode TEXT, intent TEXT, strategy TEXT,"
            "hint_level INTEGER, question TEXT, answer TEXT, guiding_question TEXT, payload BLOB,"
            "has_check INTEGER DEFAULT 0, status TEXT, knowledge TEXT, safety TEXT,"
            "created_at TEXT DEFAULT CURRENT_TIMESTAMP, expires_at TEXT, finished_at TEXT)"
        )
        conn.exec_driver_sql(
            "CREATE TABLE tutor_turn_sources ("
            "turn_id TEXT, source_number INTEGER, version_id TEXT, fragment_id TEXT,"
            "reference TEXT, score REAL, lab_excerpt TEXT, payload BLOB, cited INTEGER,"
            "PRIMARY KEY (turn_id, source_number))"
        )
    return engine


def test_versioned_keyring_rotation_and_tamper_rejection(tmp_path):
    key_path = tmp_path / "demo-fields.key"
    k1 = token_bytes(32)
    key_path.write_bytes(k1)
    _CACHE.clear()
    settings = Settings(app_profile="demo", study_field_key=key_path)
    other_profile = Settings(
        app_profile="institutional", app_origin="https://localhost:4443",
        session_cookie_secure=True, study_field_key=key_path,
    )

    rid = uuid4()
    legacy_nonce = urandom(12)
    legacy_aad = f"ausubel:fields:v1:demo:reflection:{rid}".encode()
    legacy_payload = legacy_nonce + AESGCM(k1).encrypt(
        legacy_nonce, json.dumps({"difficulty": "media"}).encode(), legacy_aad,
    )
    assert payload_key_id(legacy_payload) == "legacy:k1"
    assert not is_current_key(settings, legacy_payload)
    assert reveal(settings, "reflection", rid, legacy_payload) == {"difficulty": "media"}

    k2 = token_bytes(32)
    key_path.write_text(json.dumps({
        "version": 2,
        "active": "k2",
        "keys": {"k1": b64encode(k1).decode(), "k2": b64encode(k2).decode()},
    }))
    _CACHE.clear()
    k2_payload = seal(settings, "reflection", rid, {"difficulty": "alta"})
    assert payload_key_id(k2_payload) == "k2"
    assert is_current_key(settings, k2_payload)
    assert reveal(settings, "reflection", rid, legacy_payload) == {"difficulty": "media"}
    assert reveal(settings, "reflection", rid, k2_payload) == {"difficulty": "alta"}

    k3 = token_bytes(32)
    key_path.write_text(json.dumps({
        "version": 2,
        "active": "k3",
        "keys": {
            "k1": b64encode(k1).decode(),
            "k2": b64encode(k2).decode(),
            "k3": b64encode(k3).decode(),
        },
    }))
    _CACHE.clear()
    assert not is_current_key(settings, k2_payload)
    k3_payload = seal(settings, "reflection", rid, {"difficulty": "controlada"})
    assert payload_key_id(k3_payload) == "k3"
    assert reveal(settings, "reflection", rid, legacy_payload) == {"difficulty": "media"}
    assert reveal(settings, "reflection", rid, k2_payload) == {"difficulty": "alta"}
    assert reveal(settings, "reflection", rid, k3_payload) == {"difficulty": "controlada"}

    with pytest.raises(HTTPException) as exc:
        reveal(other_profile, "reflection", rid, k3_payload)
    assert exc.value.status_code == 503
    with pytest.raises(HTTPException):
        reveal(settings, "incident", rid, k3_payload)
    tampered = k3_payload[:-1] + bytes((k3_payload[-1] ^ 1,))
    with pytest.raises(HTTPException):
        reveal(settings, "reflection", rid, tampered)


def test_historical_tutor_migration_idempotent_and_seal_turn(tmp_path):
    key_path = tmp_path / "demo-fields.key"
    key_path.write_bytes(token_bytes(32))
    _CACHE.clear()
    settings = Settings(app_profile="demo", study_field_key=key_path)
    engine = _bootstrap_sqlite(tmp_path / "hist.db")

    tid, conv, req, subj, ver, frag = uuid4(), uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO tutor_turns (id, conversation_id, request_id, prompt_version, grade_subject_id, mode, intent, strategy, hint_level, question, answer, guiding_question, status, knowledge, safety, expires_at) "
            "VALUES (?, ?, ?, 'ausubel-3', ?, 'laboratory', 'verify', 'verification', 4, ?, ?, ?, 'ready', 'sufficient', 'safe', CURRENT_TIMESTAMP)",
            (tid.hex, conv.hex, req.hex, subj.hex, "¿Pregunta histórica sensible?", "Respuesta histórica.", "¿Qué comprobaste?"),
        )
        conn.exec_driver_sql(
            "INSERT INTO tutor_turn_sources (turn_id, source_number, version_id, fragment_id, reference, score, lab_excerpt, cited) "
            "VALUES (?, 1, ?, ?, 'Pág. 1', 0.85, 'Fragmento histórico de laboratorio', 1)",
            (tid.hex, ver.hex, frag.hex),
        )

    with Session(engine) as db, db.begin():
        preview = protect_historical_conversations(db, settings, apply=False)
        assert preview["turns_plaintext_pending"] == 1
        assert preview["sources_plaintext_pending"] == 1
        applied = protect_historical_conversations(db, settings, apply=True)
        assert applied["turns_migrated"] == 1
        assert applied["sources_migrated"] == 1
        assert applied["verified"] == 2

    with Session(engine) as db, db.begin():
        second = protect_historical_conversations(db, settings, apply=True)
        assert second["turns_plaintext_pending"] == 0
        assert second["sources_plaintext_pending"] == 0
        assert second["turns_migrated"] == 0
        row = db.get(TutorTurn, tid)
        assert row.question is None and row.answer is None and row.guiding_question is None
        assert row.has_check is True
        assert turn_texts(settings, row) == {
            "question": "¿Pregunta histórica sensible?",
            "answer": "Respuesta histórica.",
            "guiding_question": "¿Qué comprobaste?",
        }
        src = db.get(TurnSource, (tid, 1))
        assert src.lab_excerpt is None
        assert src.payload is not None
        assert b"Fragmento" not in src.payload
        assert b"Pregunta" not in row.payload

        # Prueba seal_turn directo
        seal_turn(settings, row, question="q2", answer="a2", guiding_question=None)
        assert row.has_check is False and row.question is None
        assert turn_texts(settings, row) == {"question": "q2", "answer": "a2", "guiding_question": None}

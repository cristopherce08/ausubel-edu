"""Comprobación in situ. Solo emite recuentos y estados de seguridad."""
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import engine
from app.study.completion_models import Reflection
from app.study.private import reveal, seal
from fastapi import HTTPException


cfg = get_settings()
with Session(engine) as db:
    row = db.scalar(select(Reflection).where(Reflection.submitted_at.is_not(None)).limit(1))
    assert row and row.payload
    values = reveal(cfg, "reflection", row.session_id, row.payload)
    assert values["difficulty"].encode() not in row.payload
    assert db.scalar(text("SELECT count(*) FROM user_accounts WHERE password_hash NOT LIKE '$argon2id$%'")) == 0
    assert db.scalar(text("SELECT count(*) FROM audit_events WHERE event = 'reflection_submitted'")) > 0
    audit_count = db.scalar(text("SELECT count(*) FROM audit_events WHERE event = 'teacher_timeline_read'"))
    assert audit_count > 0
    for purpose, candidate in [
        ("reflection", row.payload[:-1] + bytes((row.payload[-1] ^ 1,))),
        ("incident", row.payload),
    ]:
        try:
            reveal(cfg, purpose, row.session_id, candidate)
        except HTTPException as error:
            assert error.status_code == 503
        else:
            raise AssertionError("Un cifrado alterado fue aceptado")
    assert seal(cfg, "reflection", row.session_id, values) != row.payload
    print(f"{cfg.app_profile}: AES-256-GCM autenticado, Argon2id y {audit_count} lecturas auditadas")

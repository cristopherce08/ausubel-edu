"""Protección histórica y acceso cifrado AES-256-GCM para conversaciones del tutor."""
import argparse
import json

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.academics import models as _academics_models  # noqa: F401
from app.auth.models import AuditEvent
from app.config import Settings, get_settings
from app.curriculum import models as _curriculum_models  # noqa: F401
from app.db import engine
from app.planning import models as _planning_models  # noqa: F401
from app.study import models as _study_models  # noqa: F401
from app.study.private import reveal, seal
from app.tutor.models import TutorTurn, TurnSource


def turn_texts(settings: Settings, turn: TutorTurn) -> dict[str, str | None]:
    if turn.payload is not None:
        raw = reveal(settings, "tutor_turn", turn.id, turn.payload)
        return {
            "question": raw.get("question"),
            "answer": raw.get("answer"),
            "guiding_question": raw.get("guiding_question"),
        }
    return {
        "question": turn.question,
        "answer": turn.answer,
        "guiding_question": turn.guiding_question,
    }


def seal_turn(
    settings: Settings, turn: TutorTurn, *,
    question: str | None, answer: str | None, guiding_question: str | None,
) -> None:
    if question is None and answer is None and guiding_question is None:
        turn.payload = None
    else:
        turn.payload = seal(settings, "tutor_turn", turn.id, {
            "question": question, "answer": answer, "guiding_question": guiding_question,
        })
    turn.has_check = guiding_question is not None
    turn.question = None
    turn.answer = None
    turn.guiding_question = None


def source_excerpt(settings: Settings, row: TurnSource) -> str | None:
    if row.payload is not None:
        return reveal(settings, "tutor_turn_source", f"{row.turn_id}:{row.source_number}", row.payload).get("lab_excerpt")
    return row.lab_excerpt


def seal_source_payload(settings: Settings, turn_id, source_number: int, excerpt: str | None) -> bytes | None:
    if excerpt is None:
        return None
    return seal(settings, "tutor_turn_source", f"{turn_id}:{source_number}", {"lab_excerpt": excerpt})


def protect_historical_conversations(db: Session, settings: Settings, *, apply: bool = False) -> dict:
    turns = db.scalars(
        select(TutorTurn).where(
            TutorTurn.status != "running",
            or_(
                TutorTurn.question.is_not(None),
                TutorTurn.answer.is_not(None),
                TutorTurn.guiding_question.is_not(None),
            ),
        ).order_by(TutorTurn.created_at, TutorTurn.id)
    ).all()
    sources = db.scalars(
        select(TurnSource).where(TurnSource.lab_excerpt.is_not(None)).order_by(TurnSource.turn_id, TurnSource.source_number)
    ).all()
    protected_turns = len(db.scalars(select(TutorTurn.id).where(TutorTurn.payload.is_not(None))).all())
    protected_sources = len(db.scalars(select(TurnSource.turn_id).where(TurnSource.payload.is_not(None))).all())
    summary = {
        "profile": settings.app_profile,
        "mode": "apply" if apply else "preview",
        "turns_plaintext_pending": len(turns),
        "sources_plaintext_pending": len(sources),
        "turns_already_encrypted": protected_turns,
        "sources_already_encrypted": protected_sources,
        "turns_migrated": 0,
        "sources_migrated": 0,
        "verified": 0,
    }
    if not apply:
        return summary

    for turn in turns:
        expected = {
            "question": turn.question,
            "answer": turn.answer,
            "guiding_question": turn.guiding_question,
        }
        if turn.payload is None:
            sealed = seal(settings, "tutor_turn", turn.id, expected)
            turn.payload = sealed
        # Verifica ida y vuelta antes de borrar los campos históricos en claro.
        recovered = reveal(settings, "tutor_turn", turn.id, turn.payload)
        if recovered != expected:
            raise ValueError(f"Verificación fallida para turno {turn.id}")
        turn.has_check = expected["guiding_question"] is not None
        turn.question = None
        turn.answer = None
        turn.guiding_question = None
        summary["turns_migrated"] += 1
        summary["verified"] += 1

    for src in sources:
        expected = {"lab_excerpt": src.lab_excerpt}
        resource = f"{src.turn_id}:{src.source_number}"
        if src.payload is None:
            src.payload = seal(settings, "tutor_turn_source", resource, expected)
        recovered = reveal(settings, "tutor_turn_source", resource, src.payload)
        if recovered != expected:
            raise ValueError(f"Verificación fallida para fragmento {resource}")
        src.lab_excerpt = None
        summary["sources_migrated"] += 1
        summary["verified"] += 1

    db.add(AuditEvent(event="security.historical_data.encrypted"))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspección y cifrado histórico de conversaciones del tutor")
    parser.add_argument("--apply", action="store_true", help="Aplica el cifrado y limpia columnas en claro verificadas")
    args = parser.parse_args()
    settings = get_settings()
    with Session(engine) as db, db.begin():
        result = protect_historical_conversations(db, settings, apply=args.apply)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

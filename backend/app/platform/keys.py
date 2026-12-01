"""Inspección y re-envoltura de registros AES-256-GCM tras rotación de claves."""
import argparse
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academics import models as _academics_models  # noqa: F401
from app.auth.models import AuditEvent
from app.config import Settings, get_settings
from app.curriculum import models as _curriculum_models  # noqa: F401
from app.db import engine
from app.planning import models as _planning_models  # noqa: F401
from app.research.analysis.models import StatisticalReview, StatisticalRun
from app.research.models import (
    ApplicationIncident, Authorization, ExpertReview, Response,
)
from app.study import models as _study_models  # noqa: F401
from app.study.completion_models import (
    AttendanceReview, ProtocolIncident, Reflection, TeacherNoteRevision,
)
from app.study.private import is_current_key, keyring_summary, payload_key_id, reveal, seal
from app.tutor.models import TutorTurn, TurnSource


ENCRYPTED_TARGETS = (
    ("study_reflections", Reflection, "reflection", "session_id", ("payload",)),
    ("learning_teacher_note_revisions", TeacherNoteRevision, "observation", lambda r: f"{r.note_id}:{r.revision}", ("payload",)),
    ("learning_protocol_incidents", ProtocolIncident, "incident", "id", ("payload",)),
    ("intervention_attendance_reviews", AttendanceReview, "attendance", lambda r: f"{r.slot_id}:{r.student_id}:{r.revision}", ("payload",)),
    ("research_authorizations", Authorization, "research_authorization", "id", ("evidence",)),
    ("research_expert_reviews", ExpertReview, "research_expert", "expert_id", ("payload",)),
    ("research_responses", Response, "research_answers", "id", ("payload",)),
    ("research_responses", Response, "research_score", "id", ("grade",)),
    ("research_application_incidents", ApplicationIncident, "research_incident", "id", ("note",)),
    ("research_statistical_runs", StatisticalRun, "analysis_snapshot", "id", ("snapshot",)),
    ("research_statistical_runs", StatisticalRun, "analysis_result", "id", ("result",)),
    ("research_statistical_runs", StatisticalRun, "analysis_engine", "id", ("engine_source",)),
    ("research_statistical_runs", StatisticalRun, "analysis_report", "id", ("report",)),
    ("research_statistical_reviews", StatisticalReview, "analysis_review", "id", ("evidence",)),
    ("tutor_turns", TutorTurn, "tutor_turn", "id", ("payload",)),
    ("tutor_turn_sources", TurnSource, "tutor_turn_source", lambda r: f"{r.turn_id}:{r.source_number}", ("payload",)),
)


def _resource_id(row, spec):
    return spec(row) if callable(spec) else getattr(row, spec)


def rewrap_database(db: Session, settings: Settings, *, apply: bool = False) -> dict:
    summary = keyring_summary(settings.study_field_key)
    key_counts: dict[str, int] = {}
    targets: dict[str, dict] = {}
    total_pending = 0
    total_rewrapped = 0

    for table, model, purpose, res_spec, cols in ENCRYPTED_TARGETS:
        for col in cols:
            column_attr = getattr(model, col)
            rows = db.scalars(select(model).where(column_attr.is_not(None))).all()
            pending = 0
            rewrapped = 0
            for row in rows:
                blob = getattr(row, col)
                kid = payload_key_id(blob)
                key_counts[kid] = key_counts.get(kid, 0) + 1
                if not is_current_key(settings, blob):
                    pending += 1
                    if apply:
                        res = _resource_id(row, res_spec)
                        data = reveal(settings, purpose, res, blob)
                        new_blob = seal(settings, purpose, res, data)
                        if reveal(settings, purpose, res, new_blob) != data:
                            raise ValueError(f"Error de re-cifrado en {table}.{col} ({res})")
                        setattr(row, col, new_blob)
                        rewrapped += 1
            total_pending += pending
            total_rewrapped += rewrapped
            targets[f"{table}.{col}"] = {"total": len(rows), "pending_rewrap": pending, "rewrapped": rewrapped}

    if apply:
        db.add(AuditEvent(event="security.keys.rewrapped"))
    return {
        "profile": settings.app_profile,
        "keyring": summary,
        "mode": "apply" if apply else "preview",
        "key_distribution_before": key_counts,
        "total_pending": total_pending,
        "total_rewrapped": total_rewrapped,
        "targets": targets,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspección y re-envoltura de registros cifrados tras rotación")
    parser.add_argument("action", nargs="?", default="rewrap", choices=("rewrap",))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    with Session(engine) as db, db.begin():
        result = rewrap_database(db, settings, apply=args.apply)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

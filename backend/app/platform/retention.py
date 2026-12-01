"""Políticas técnicas configurables de retención y depuración local con confirmación explícita."""
import argparse
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.academics import models as _academics_models  # noqa: F401
from app.auth.models import AuditEvent
from app.config import Settings, get_settings
from app.curriculum.models import MaterialVersion
from app.db import engine
from app.planning import models as _planning_models  # noqa: F401
from app.research.analysis.models import StatisticalReview, StatisticalRun
from app.research.models import Inclusion, Participant, Response, Study
from app.study.completion_models import LessonSummary, Reflection
from app.study.models import StudyEvent, StudySession
from app.tutor.models import TutorTurn, TurnSource


ACTIVE_PHASES = ("planning", "execution", "reflection_pending", "reflection")
CATEGORIES = (
    "conversations",
    "reflection_drafts",
    "activity_events",
    "audit_events",
    "generated_reports",
    "statistical_runs",
    "temp_files",
    "withdrawn_participants",
)


@dataclass(frozen=True)
class RetentionPolicy:
    conversations_days: int
    reflection_drafts_days: int = 30
    activity_events_days: int = 180
    audit_events_days: int = 365
    generated_reports_days: int = 90
    statistical_runs_days: int = 180
    temp_files_days: int = 7
    withdrawn_days: int = 30

    @classmethod
    def from_settings(cls, settings: Settings, **overrides: int | None) -> "RetentionPolicy":
        base = cls(conversations_days=settings.tutor_retention_days)
        updates = {k: v for k, v in overrides.items() if v is not None}
        for key, value in updates.items():
            if value < 1:
                raise ValueError(f"El plazo técnico {key} debe ser >= 1 día")
        return cls(**{**base.__dict__, **updates})


def expected_confirmation(profile: str) -> str:
    return f"CONFIRMAR-RETENCION-{profile.upper()}"


def run_retention(
    db: Session,
    settings: Settings,
    policy: RetentionPolicy,
    *,
    apply: bool = False,
    confirm: str | None = None,
    categories: tuple[str, ...] = CATEGORIES,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(UTC)
    if apply and confirm != expected_confirmation(settings.app_profile):
        raise ValueError(
            f"Se requiere confirmación explícita '--confirm {expected_confirmation(settings.app_profile)}' para aplicar cambios"
        )

    selected = set(categories)
    unknown = selected - set(CATEGORIES)
    if unknown:
        raise ValueError(f"Categorías desconocidas: {', '.join(sorted(unknown))}")

    active_sessions = list(
        db.scalars(select(StudySession.id).where(StudySession.phase.in_(ACTIVE_PHASES))).all()
    )
    running_turns = db.scalar(select(func.count()).select_from(TutorTurn).where(TutorTurn.status == "running")) or 0
    active_jobs = db.scalar(
        select(func.count()).select_from(MaterialVersion).where(MaterialVersion.technical.in_(("queued", "running")))
    ) or 0
    reviewed_run_ids = set(
        db.scalars(select(StatisticalReview.run_id).where(StatisticalReview.status == "reviewed")).all()
    )
    active_study_ids = set(
        db.scalars(select(Study.id).where(Study.state == "active")).all()
    )

    items: dict[str, dict] = {}

    if "conversations" in selected:
        cutoff = now - timedelta(days=policy.conversations_days)
        cond = (
            TutorTurn.created_at < cutoff,
            TutorTurn.status != "running",
        )
        turns_ids = list(db.scalars(select(TutorTurn.id).where(*cond)).all())
        redacted_sources = 0
        if apply and turns_ids:
            db.execute(
                update(TurnSource).where(TurnSource.turn_id.in_(turns_ids)).values(lab_excerpt=None, payload=None)
            )
            redacted_sources = db.execute(
                update(TutorTurn)
                .where(TutorTurn.id.in_(turns_ids))
                .values(question=None, answer=None, guiding_question=None, payload=None, has_check=False)
            ).rowcount or 0
        items["conversations"] = {
            "days": policy.conversations_days,
            "eligible": len(turns_ids),
            "blocked_running": int(running_turns),
            "applied": redacted_sources,
            "action": "redactar textos y cargas cifradas vencidas",
        }

    if "reflection_drafts" in selected:
        cutoff = now - timedelta(days=policy.reflection_drafts_days)
        draft_cond = [
            Reflection.submitted_at.is_(None),
            Reflection.updated_at < cutoff,
        ]
        if active_sessions:
            draft_cond.append(~Reflection.session_id.in_(active_sessions))
        summarized = select(LessonSummary.session_id)
        draft_cond.append(~Reflection.session_id.in_(summarized))
        eligible = list(db.scalars(select(Reflection.session_id).where(*draft_cond)).all())
        blocked = db.scalar(
            select(func.count()).select_from(Reflection).where(
                Reflection.submitted_at.is_(None),
                Reflection.updated_at < cutoff,
                Reflection.session_id.in_(active_sessions) if active_sessions else False,
            )
        ) or 0 if active_sessions else 0
        removed = 0
        if apply and eligible:
            removed = db.execute(delete(Reflection).where(Reflection.session_id.in_(eligible))).rowcount or 0
        items["reflection_drafts"] = {
            "days": policy.reflection_drafts_days,
            "eligible": len(eligible),
            "blocked_active_sessions": int(blocked),
            "applied": removed,
            "action": "eliminar borradores no enviados sin sesión activa",
        }

    if "activity_events" in selected:
        cutoff = now - timedelta(days=policy.activity_events_days)
        cond = [StudyEvent.occurred_at < cutoff]
        if active_sessions:
            cond.append(~StudyEvent.session_id.in_(active_sessions))
        eligible_count = db.scalar(select(func.count()).select_from(StudyEvent).where(*cond)) or 0
        removed = 0
        if apply and eligible_count:
            removed = db.execute(delete(StudyEvent).where(*cond)).rowcount or 0
        items["activity_events"] = {
            "days": policy.activity_events_days,
            "eligible": int(eligible_count),
            "blocked_active_sessions": len(active_sessions),
            "applied": removed,
            "action": "depurar eventos operativos de actividad fuera de sesiones activas",
        }

    if "audit_events" in selected:
        cutoff = now - timedelta(days=policy.audit_events_days)
        eligible_count = db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.occurred_at < cutoff)) or 0
        removed = 0
        if apply and eligible_count:
            removed = db.execute(delete(AuditEvent).where(AuditEvent.occurred_at < cutoff)).rowcount or 0
        items["audit_events"] = {
            "days": policy.audit_events_days,
            "eligible": int(eligible_count),
            "applied": removed,
            "action": "depurar registros de auditoría vencidos",
        }

    if "generated_reports" in selected or "statistical_runs" in selected:
        run_days = policy.statistical_runs_days if "statistical_runs" in selected else policy.generated_reports_days
        cutoff = now - timedelta(days=run_days)
        candidates = db.scalars(
            select(StatisticalRun).where(
                StatisticalRun.profile == settings.app_profile,
                StatisticalRun.created_at < cutoff,
            )
        ).all()
        eligible_runs = [
            r.id for r in candidates
            if r.id not in reviewed_run_ids and r.study_id not in active_study_ids
        ]
        blocked_reviewed = sum(r.id in reviewed_run_ids for r in candidates)
        blocked_active_study = sum(r.id not in reviewed_run_ids and r.study_id in active_study_ids for r in candidates)
        removed_runs = 0
        if apply and "statistical_runs" in selected and eligible_runs:
            db.execute(delete(StatisticalReview).where(StatisticalReview.run_id.in_(eligible_runs)))
            removed_runs = db.execute(delete(StatisticalRun).where(StatisticalRun.id.in_(eligible_runs))).rowcount or 0
        if "generated_reports" in selected:
            # Cuenta archivos temporales de reportes en staging + ejecuciones con informe vencidas no revisadas.
            items["generated_reports"] = {
                "days": policy.generated_reports_days,
                "eligible": len(eligible_runs),
                "protected_reviewed": blocked_reviewed,
                "applied": removed_runs if "statistical_runs" in selected else 0,
                "action": "informes estadísticos congelados no revisados fuera de estudios activos",
            }
        if "statistical_runs" in selected:
            items["statistical_runs"] = {
                "days": policy.statistical_runs_days,
                "eligible": len(eligible_runs),
                "protected_reviewed": blocked_reviewed,
                "blocked_active_study": blocked_active_study,
                "applied": removed_runs,
                "action": "depurar ejecuciones estadísticas y snapshots no revisados",
            }

    if "temp_files" in selected:
        cutoff_ts = (now - timedelta(days=policy.temp_files_days)).timestamp()
        storage_root = settings.document_root
        registered_versions = {str(vid) for vid in db.scalars(select(MaterialVersion.id)).all()}
        tmp_candidates: list[Path] = []
        if storage_root.is_dir():
            tmp_dir = storage_root / "tmp"
            if tmp_dir.is_dir():
                for path in tmp_dir.rglob("*"):
                    if path.is_file() and path.stat().st_mtime < cutoff_ts:
                        tmp_candidates.append(path)
            for path in storage_root.iterdir():
                if not path.is_file():
                    continue
                if path.stem not in registered_versions and path.suffix in {".tmp", ".part"} and path.stat().st_mtime < cutoff_ts:
                    tmp_candidates.append(path)
        deleted_files = 0
        if apply and active_jobs == 0:
            for path in tmp_candidates:
                path.unlink(missing_ok=True)
                deleted_files += 1
        items["temp_files"] = {
            "days": policy.temp_files_days,
            "eligible": 0 if active_jobs > 0 else len(tmp_candidates),
            "blocked_active_jobs": int(active_jobs),
            "applied": deleted_files,
            "action": "eliminar archivos temporales huérfanos en almacenamiento local",
        }

    if "withdrawn_participants" in selected:
        cutoff = now - timedelta(days=policy.withdrawn_days)
        withdrawn = db.scalars(
            select(Participant).where(Participant.state == "withdrawn", Participant.joined_at < cutoff)
        ).all()
        included_ids = set(db.scalars(select(Inclusion.participant_id)).all())
        draft_responses_purged = 0
        protected_scientific = 0
        eligible_participants = []
        for person in withdrawn:
            if person.id in included_ids:
                protected_scientific += 1
                continue
            submitted = db.scalar(
                select(func.count()).select_from(Response).where(
                    Response.participant_id == person.id, Response.submitted_at.is_not(None),
                )
            ) or 0
            if submitted > 0:
                protected_scientific += 1
                continue
            eligible_participants.append(person.id)
        if apply and eligible_participants:
            draft_responses_purged = db.execute(
                delete(Response).where(
                    Response.participant_id.in_(eligible_participants), Response.submitted_at.is_(None),
                )
            ).rowcount or 0
        items["withdrawn_participants"] = {
            "days": policy.withdrawn_days,
            "eligible_participants": len(eligible_participants),
            "protected_scientific_traceability": protected_scientific,
            "applied_draft_responses": draft_responses_purged,
            "action": "limpiar borradores abiertos de participantes retirados conservando trazabilidad científica",
        }

    if apply:
        db.add(AuditEvent(event="retention.executed"))

    return {
        "profile": settings.app_profile,
        "mode": "apply" if apply else "preview",
        "executed_at": now.isoformat(),
        "dependencies": {
            "active_sessions": len(active_sessions),
            "running_tutor_turns": int(running_turns),
            "active_worker_jobs": int(active_jobs),
            "reviewed_statistical_runs_protected": len(reviewed_run_ids),
            "active_studies_protected": len(active_study_ids),
        },
        "policy_notice": (
            "Los plazos mostrados son parámetros técnicos operativos; "
            "cualquier eliminación sobre perfil institucional exige aprobación previa del comité de ética e institución."
        ),
        "categories": items,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Ejecuta las depuraciones elegibles (por defecto solo vista previa)")
    parser.add_argument("--confirm", help="Cadena exacta de confirmación requerida con --apply")
    parser.add_argument("--only", nargs="*", choices=CATEGORIES, default=list(CATEGORIES))
    parser.add_argument("--days-conversations", type=int)
    parser.add_argument("--days-drafts", type=int)
    parser.add_argument("--days-events", type=int)
    parser.add_argument("--days-audit", type=int)
    parser.add_argument("--days-reports", type=int)
    parser.add_argument("--days-runs", type=int)
    parser.add_argument("--days-temp", type=int)
    parser.add_argument("--days-withdrawn", type=int)
    args = parser.parse_args()

    settings = get_settings()
    policy = RetentionPolicy.from_settings(
        settings,
        conversations_days=args.days_conversations,
        reflection_drafts_days=args.days_drafts,
        activity_events_days=args.days_events,
        audit_events_days=args.days_audit,
        generated_reports_days=args.days_reports,
        statistical_runs_days=args.days_runs,
        temp_files_days=args.days_temp,
        withdrawn_days=args.days_withdrawn,
    )
    with Session(engine) as db, db.begin():
        result = run_retention(
            db, settings, policy,
            apply=args.apply, confirm=args.confirm, categories=tuple(args.only),
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

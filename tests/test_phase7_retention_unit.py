"""Pruebas unitarias de políticas técnicas de retención, dependencias y confirmación explícita."""
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

os.environ.setdefault("POSTGRES_PASSWORD", "unit-test-only-padding-24chars")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.auth.models import AuditEvent
from app.config import Settings
from app.curriculum.models import MaterialVersion
from app.platform.retention import RetentionPolicy, expected_confirmation, run_retention
from app.research.analysis.models import StatisticalReview, StatisticalRun
from app.research.models import Participant, Response
from app.study.completion_models import Reflection
from app.study.models import StudyEvent, StudySession
from app.tutor.models import TutorTurn


def _db(path: Path):
    eng = create_engine(f"sqlite:///{path}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE audit_events (id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT, actor_id TEXT, occurred_at TEXT)")
        c.exec_driver_sql("CREATE TABLE learning_sessions (id TEXT PRIMARY KEY, student_id TEXT, goal_id TEXT, plan_revision INTEGER, offering_id TEXT, unit_id TEXT, topic_id TEXT, scheduled_at TEXT, mode TEXT, phase TEXT, planning_seconds INTEGER, execution_seconds INTEGER, reflection_seconds INTEGER, planning_ms INTEGER, execution_ms INTEGER, active_ms INTEGER, idle_ms INTEGER, paused_ms INTEGER, sampled_at TEXT, started_at TEXT, ended_at TEXT, paused_at TEXT, last_interaction TEXT, active_subgoal_id TEXT)")
        c.exec_driver_sql("CREATE TABLE study_reflections (session_id TEXT PRIMARY KEY, revision INTEGER, payload BLOB, shared INTEGER, started_at TEXT, updated_at TEXT, submitted_at TEXT)")
        c.exec_driver_sql("CREATE TABLE learning_summaries (session_id TEXT PRIMARY KEY, facts TEXT, completed_at TEXT)")
        c.exec_driver_sql("CREATE TABLE learning_events (session_id TEXT, request_id TEXT, kind TEXT, occurred_at TEXT, details TEXT, PRIMARY KEY (session_id, request_id))")
        c.exec_driver_sql("CREATE TABLE tutor_turns (id TEXT PRIMARY KEY, conversation_id TEXT, request_id TEXT, prompt_version TEXT, grade_subject_id TEXT, unit_id TEXT, topic_id TEXT, mode TEXT, intent TEXT, strategy TEXT, hint_level INTEGER, question TEXT, answer TEXT, guiding_question TEXT, payload BLOB, has_check INTEGER, status TEXT, knowledge TEXT, safety TEXT, created_at TEXT, expires_at TEXT, finished_at TEXT)")
        c.exec_driver_sql("CREATE TABLE tutor_turn_sources (turn_id TEXT, source_number INTEGER, version_id TEXT, fragment_id TEXT, reference TEXT, score REAL, lab_excerpt TEXT, payload BLOB, cited INTEGER, PRIMARY KEY (turn_id, source_number))")
        c.exec_driver_sql("CREATE TABLE material_versions (id TEXT PRIMARY KEY, material_id TEXT, number INTEGER, uploaded_by TEXT, approved_by TEXT, uploaded_at TEXT, approved_at TEXT, filename TEXT, suffix TEXT, size INTEGER, sha256 TEXT, approval TEXT, technical TEXT, operation TEXT, job_token TEXT, attempts INTEGER, available_at TEXT, error TEXT, paragraphs TEXT, fragment_count INTEGER, collection TEXT, model_state TEXT)")
        c.exec_driver_sql("CREATE TABLE research_studies (id TEXT PRIMARY KEY, owner_id TEXT, section_id TEXT, period_id TEXT, program_id TEXT, title TEXT, description TEXT, institution TEXT, state TEXT, revision INTEGER, created_at TEXT)")
        c.exec_driver_sql("CREATE TABLE research_statistical_runs (id TEXT PRIMARY KEY, study_id TEXT, cohort_id TEXT, actor_id TEXT, profile TEXT, dataset_sha256 TEXT, engine_sha256 TEXT, engine_version TEXT, libraries TEXT, options TEXT, snapshot BLOB, result BLOB, engine_source BLOB, report BLOB, created_at TEXT)")
        c.exec_driver_sql("CREATE TABLE research_statistical_reviews (id TEXT PRIMARY KEY, run_id TEXT, actor_id TEXT, status TEXT, evidence BLOB, reviewed_at TEXT)")
        c.exec_driver_sql("CREATE TABLE research_participants (id TEXT PRIMARY KEY, study_id TEXT, cohort_id TEXT, user_id TEXT, code TEXT, state TEXT, joined_at TEXT)")
        c.exec_driver_sql("CREATE TABLE research_inclusion_decisions (id TEXT PRIMARY KEY, participant_id TEXT, actor_id TEXT, included INTEGER, reason TEXT, criteria TEXT, recorded_at TEXT)")
        c.exec_driver_sql("CREATE TABLE research_responses (id TEXT PRIMARY KEY, application_id TEXT, participant_id TEXT, revision INTEGER, answered INTEGER, payload BLOB, grade BLOB, started_at TEXT, submitted_at TEXT, updated_at TEXT)")
    return eng


def test_retention_preview_dependencies_confirm_and_apply(tmp_path):
    storage = tmp_path / "storage"
    (storage / "tmp").mkdir(parents=True)
    stale_tmp = storage / "tmp" / "old.tmp"
    stale_tmp.write_text("temp")
    old_ts = (datetime.now(UTC) - timedelta(days=20)).timestamp()
    os.utime(stale_tmp, (old_ts, old_ts))

    key_file = tmp_path / "fields.key"
    key_file.write_bytes(b"0" * 32)
    settings = Settings(app_profile="demo", document_root=storage, study_field_key=key_file)
    engine = _db(tmp_path / "ret.db")

    now = datetime.now(UTC)
    old_dt = (now - timedelta(days=400)).isoformat()
    active_sess = uuid4()
    done_sess = uuid4()
    turn_id = uuid4()
    study_id = uuid4()
    rev_run = uuid4()
    unrev_run = uuid4()
    p_withdrawn = uuid4()
    resp_draft = uuid4()

    with engine.begin() as c:
        c.exec_driver_sql("INSERT INTO learning_sessions (id, phase) VALUES (?, 'execution'), (?, 'completed')", (active_sess.hex, done_sess.hex))
        c.exec_driver_sql("INSERT INTO study_reflections (session_id, updated_at, submitted_at) VALUES (?, ?, NULL), (?, ?, NULL)", (active_sess.hex, old_ts, done_sess.hex, old_dt))
        c.exec_driver_sql("UPDATE study_reflections SET updated_at = ? WHERE session_id = ?", (old_dt, active_sess.hex))
        c.exec_driver_sql("INSERT INTO learning_events (session_id, request_id, kind, occurred_at) VALUES (?, ?, 'tick', ?), (?, ?, 'tick', ?)", (active_sess.hex, uuid4().hex, old_dt, done_sess.hex, uuid4().hex, old_dt))
        c.exec_driver_sql("INSERT INTO audit_events (event, occurred_at) VALUES ('login', ?)", (old_dt,))
        c.exec_driver_sql("INSERT INTO tutor_turns (id, status, payload, has_check, created_at) VALUES (?, 'ready', ?, 1, ?)", (turn_id.hex, b"secret-bytes", old_dt))
        c.exec_driver_sql("INSERT INTO research_studies (id, state) VALUES (?, 'closed')", (study_id.hex,))
        c.exec_driver_sql("INSERT INTO research_statistical_runs (id, study_id, cohort_id, actor_id, profile, created_at) VALUES (?, ?, ?, ?, 'demo', ?), (?, ?, ?, ?, 'demo', ?)", (rev_run.hex, study_id.hex, uuid4().hex, uuid4().hex, old_dt, unrev_run.hex, study_id.hex, uuid4().hex, uuid4().hex, old_dt))
        c.exec_driver_sql("INSERT INTO research_statistical_reviews (id, run_id, actor_id, status) VALUES (?, ?, ?, 'reviewed')", (uuid4().hex, rev_run.hex, uuid4().hex))
        c.exec_driver_sql("INSERT INTO research_participants (id, study_id, cohort_id, code, state, joined_at) VALUES (?, ?, ?, 'EST-1', 'withdrawn', ?)", (p_withdrawn.hex, study_id.hex, uuid4().hex, old_dt))
        c.exec_driver_sql("INSERT INTO research_responses (id, application_id, participant_id, revision, answered, submitted_at) VALUES (?, ?, ?, 1, 2, NULL)", (resp_draft.hex, uuid4().hex, p_withdrawn.hex))

    policy = RetentionPolicy.from_settings(settings)
    with Session(engine) as db:
        preview = run_retention(db, settings, policy, apply=False, now=now)
        assert preview["mode"] == "preview"
        assert preview["categories"]["conversations"]["eligible"] == 1
        assert preview["categories"]["reflection_drafts"]["eligible"] == 1
        assert preview["categories"]["reflection_drafts"]["blocked_active_sessions"] == 1
        assert preview["categories"]["activity_events"]["eligible"] == 1
        assert preview["categories"]["audit_events"]["eligible"] == 1
        assert preview["categories"]["statistical_runs"]["eligible"] == 1
        assert preview["categories"]["statistical_runs"]["protected_reviewed"] == 1
        assert preview["categories"]["temp_files"]["eligible"] == 1
        assert preview["categories"]["withdrawn_participants"]["eligible_participants"] == 1
        assert stale_tmp.exists()

        with pytest.raises(ValueError):
            run_retention(db, settings, policy, apply=True, confirm="INCORRECTO", now=now)

    with Session(engine) as db, db.begin():
        applied = run_retention(
            db, settings, policy,
            apply=True, confirm=expected_confirmation("demo"), now=now,
        )
        assert applied["mode"] == "apply"
        assert applied["categories"]["conversations"]["applied"] == 1
        assert applied["categories"]["reflection_drafts"]["applied"] == 1
        assert applied["categories"]["activity_events"]["applied"] == 1
        assert applied["categories"]["audit_events"]["applied"] == 1
        assert applied["categories"]["statistical_runs"]["applied"] == 1
        assert applied["categories"]["temp_files"]["applied"] == 1
        assert applied["categories"]["withdrawn_participants"]["applied_draft_responses"] == 1
        assert not stale_tmp.exists()
        # Sesión activa, ejecución revisada y rastro de auditoría de la propia depuración permanecen intactos
        assert db.get(Reflection, active_sess) is not None
        assert db.get(StatisticalRun, rev_run) is not None
        assert db.get(StatisticalRun, unrev_run) is None
        assert db.scalar(select(AuditEvent).where(AuditEvent.event == "retention.executed")) is not None

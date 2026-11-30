from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academics.access import courses, require_context
from app.auth.models import UserAccount
from app.config import Settings
from app.planning.models import GoalRevision, StudyGoal
from app.planning.routes import goal_view
from app.study.models import StudyAlert, StudyEvent, StudySession


RUNNING_PHASES = ("planning", "execution")
ALERTS = {
    "phase": "Elige qué submeta quieres abordar primero y comprueba que apunte a tu meta.",
    "subgoal": "¿Qué te falta para terminar este paso? Decide si conviene ajustar el tiempo o la estrategia.",
    "help": "Ya probaste varias pistas. ¿Qué parte puedes explicar y en cuál conviene pedir ayuda?",
    "idle": "Si estás estudiando fuera de la pantalla, puedes seguir. Al volver, revisa si vas hacia tu meta.",
    "requested": "Haz una pausa breve para comprobar qué avanzaste y elegir tu siguiente paso.",
}


@dataclass
class Clock:
    planning_ms: int
    execution_ms: int
    active_ms: int
    idle_ms: int
    paused_ms: int
    wall_ms: int
    remaining_ms: int


def milliseconds(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds() * 1000))


def clock(session: StudySession, now: datetime, settings: Settings) -> Clock:
    plan, execution = session.planning_ms, session.execution_ms
    active, idle, paused = session.active_ms, session.idle_ms, session.paused_ms
    if session.phase in RUNNING_PHASES:
        delta = milliseconds(session.sampled_at, now)
        if session.paused_at:
            paused += delta
        else:
            in_plan = session.phase == "planning"
            cap = session.planning_seconds * 1000 if in_plan else session.execution_seconds * 1000
            countable = min(delta, max(0, cap - (plan if in_plan else execution)))
            lease = session.last_interaction + timedelta(seconds=settings.study_presence_seconds) if session.last_interaction else session.sampled_at
            detected = min(countable, milliseconds(session.sampled_at, min(now, lease)))
            if in_plan:
                plan += countable
            else:
                execution += countable
            active += detected
            idle += countable - detected
    remaining = {
        "scheduled": session.planning_seconds * 1000,
        "planning": session.planning_seconds * 1000 - plan,
        "execution": session.execution_seconds * 1000 - execution,
        "reflection_pending": session.reflection_seconds * 1000,
    }.get(session.phase, 0)
    wall = milliseconds(session.started_at, session.ended_at or now) if session.started_at else 0
    return Clock(plan, execution, active, idle, paused, wall, remaining)


def sample(session: StudySession, now: datetime, settings: Settings, interaction: bool = False) -> Clock:
    current = clock(session, now, settings)
    for field in ("planning_ms", "execution_ms", "active_ms", "idle_ms", "paused_ms"):
        setattr(session, field, getattr(current, field))
    session.sampled_at = now
    if interaction and not session.paused_at and session.phase in RUNNING_PHASES:
        session.last_interaction = now
    return current


def owned(db: Session, session_id: UUID, actor_id: UUID, lock: bool = False) -> StudySession:
    query = select(StudySession).where(StudySession.id == session_id, StudySession.student_id == actor_id)
    lesson = db.scalar(query.with_for_update() if lock else query)
    if not lesson:
        raise HTTPException(404, "Sesión no disponible")
    return lesson


def authorized_course(db: Session, user: UserAccount, offering_id: UUID):
    course = next((item for item in courses(db, user) if item.offering_id == offering_id), None)
    if not course:
        raise HTTPException(404, "Curso no disponible para esta cuenta")
    return course


def goal_for(db: Session, goal_id: UUID, user: UserAccount, lock: bool = False) -> StudyGoal:
    query = select(StudyGoal).where(StudyGoal.id == goal_id, StudyGoal.student_id == user.id)
    goal = db.scalar(query.with_for_update() if lock else query)
    if not goal:
        raise HTTPException(404, "Meta no disponible")
    return goal


def current_scope(db: Session, lesson: StudySession, user: UserAccount):
    course = authorized_course(db, user, lesson.offering_id)
    context = require_context(db, user, course.grade_subject_id, lesson.unit_id, lesson.topic_id)
    return course, context


def snapshot(db: Session, lesson: StudySession) -> dict:
    entry = db.get(GoalRevision, (lesson.goal_id, lesson.plan_revision))
    return entry.snapshot


def save_progress(db: Session, lesson: StudySession, goal: StudyGoal, now: datetime) -> None:
    goal.revision += 1
    goal.updated_at = now
    db.flush()
    view = goal_view(db, goal)
    db.add(GoalRevision(goal_id=goal.id, revision=goal.revision, snapshot=view.model_dump(mode="json")))
    db.flush()
    lesson.plan_revision = goal.revision


def seen(db: Session, lesson: StudySession, request_id: UUID, kind: str) -> bool:
    entry = db.get(StudyEvent, (lesson.id, request_id))
    if entry and entry.kind != kind:
        raise HTTPException(409, "Esta solicitud ya se usó para otra acción")
    return entry is not None


def record(db: Session, lesson: StudySession, request_id: UUID, kind: str, **details) -> None:
    db.add(StudyEvent(session_id=lesson.id, request_id=request_id, kind=kind, details=details))


def monitoring_candidate(lesson: StudySession, settings: Settings, step_count: int, idle_seconds: float) -> str | None:
    allotted = lesson.execution_seconds * 1000 // max(1, step_count)
    if lesson.subgoal_started_ms is not None and lesson.execution_ms - lesson.subgoal_started_ms >= allotted:
        return "subgoal"
    return "idle" if idle_seconds >= settings.study_idle_alert_seconds else None


def maybe_alert(
    db: Session, lesson: StudySession, now: datetime, settings: Settings,
    *, candidate: str | None = None, idle_seconds: float = 0,
) -> None:
    if lesson.phase != "execution" or lesson.paused_at or not clock(lesson, now, settings).remaining_ms:
        return
    if candidate is None:
        candidate = monitoring_candidate(lesson, settings, len(snapshot(db, lesson)["subgoals"]), idle_seconds)
    if candidate is None:
        return
    previous = db.scalars(select(StudyAlert).where(StudyAlert.session_id == lesson.id).order_by(
        StudyAlert.created_at.desc(),
    ).limit(settings.study_alert_limit)).all()
    if len(previous) >= settings.study_alert_limit:
        return
    if previous and milliseconds(previous[0].created_at, now) < settings.study_alert_gap_seconds * 1000:
        return
    if candidate != "requested" and any(alert.rule == candidate for alert in previous):
        return
    if any(alert.disposition == "open" for alert in previous) and candidate != "requested":
        return
    db.add(StudyAlert(session_id=lesson.id, rule=candidate, created_at=now))



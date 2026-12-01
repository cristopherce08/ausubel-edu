from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.academics.access import courses, require_context
from app.auth.dependencies import Config, Database, check_origin, require_permission
from app.auth.models import UserAccount
from app.study.models import StudyAlert, StudyEvent, StudySession
from app.study.service import (
    ALERTS, RUNNING_PHASES, authorized_course, clock, current_scope, goal_for,
    maybe_alert, owned, record, sample, save_progress, seen, snapshot,
)
from app.tutor.models import Conversation, TutorTurn, Understanding


router = APIRouter(prefix="/study", tags=["Sesiones de aprendizaje"])
Student = Annotated[UserAccount, Depends(require_permission("study:own"))]
Teacher = Annotated[UserAccount, Depends(require_permission("study:groups"))]
origin = [Depends(check_origin)]


class NewSession(BaseModel):
    goal_id: UUID
    request_id: UUID
    mode: Literal["demo", "experimental"] = "demo"


class SessionAction(BaseModel):
    request_id: UUID
    action: Literal["start", "execute", "pause", "resume", "finish", "cancel", "heartbeat", "subgoal_start", "subgoal_done", "alert"]
    reason: Literal["break", "connection", "materials", "accessibility", "other"] | None = None
    confirmed: bool = False
    interacted: bool = False
    subgoal_id: UUID | None = None


class AlertAction(BaseModel):
    request_id: UUID
    disposition: Literal["accepted", "dismissed"]


class CheckAction(BaseModel):
    request_id: UUID
    outcome: Literal["clear", "practice", "question"]


class AlertView(BaseModel):
    id: UUID
    rule: str
    text: str
    disposition: str
    created_at: datetime


class SessionView(BaseModel):
    id: UUID
    goal_id: UUID
    title: str
    phase: str
    mode: str
    scheduled_at: datetime
    started_at: datetime | None
    paused: bool
    times: dict[str, int]
    budgets: dict[str, int]
    active_subgoal_id: UUID | None


class SessionDetail(SessionView):
    plan: dict
    curriculum: dict | None
    alerts: list[AlertView]
    counts: dict[str, int]


class EventView(BaseModel):
    kind: str
    occurred_at: datetime
    details: dict


class GroupSession(SessionView):
    student_code: str
    attendance: str
    subgoals_done: int
    subgoals_total: int
    subgoals: list[dict[str, str | bool]]
    hints: int
    technical_incidents: int


def session_view(db: Database, lesson: StudySession, settings: Config) -> SessionView:
    return SessionView(
        id=lesson.id, goal_id=lesson.goal_id, title=snapshot(db, lesson)["title"],
        phase=lesson.phase, mode=lesson.mode, scheduled_at=lesson.scheduled_at, started_at=lesson.started_at,
        paused=lesson.paused_at is not None, times=asdict(clock(lesson, datetime.now(UTC), settings)),
        budgets={"planning": lesson.planning_seconds, "execution": lesson.execution_seconds, "reflection": lesson.reflection_seconds},
        active_subgoal_id=lesson.active_subgoal_id,
    )


def counts(db: Database, lesson: StudySession) -> dict[str, int]:
    conversation = db.scalar(select(Conversation.id).where(Conversation.session_id == lesson.id))
    turns = list(db.scalars(select(TutorTurn).where(TutorTurn.conversation_id == conversation))) if conversation else []
    return {
        "consultations": len(turns), "hints": sum(turn.intent == "hint" for turn in turns),
        "hints_given": sum(turn.hint_level > 0 and turn.knowledge == "sufficient" and turn.status == "ready" for turn in turns),
        "responses": sum(turn.status == "ready" for turn in turns),
        "checks": sum(turn.intent == "verify" and turn.guiding_question is not None for turn in turns),
        "checked": db.scalar(select(func.count()).select_from(Understanding).where(
            Understanding.turn_id.in_([turn.id for turn in turns])
        )) if turns else 0,
        "incidents": sum(turn.status == "failed" for turn in turns),
    }


def detail(db: Database, lesson: StudySession, actor: UserAccount, settings: Config) -> SessionDetail:
    try:
        course, context = current_scope(db, lesson, actor)
        unit = next((entry for entry in context.units if entry.id == lesson.unit_id), None)
        topic = next((entry for entry in unit.topics if entry.id == lesson.topic_id), None) if unit else None
        curriculum = {
            "id": context.id, "subject": course.subject, "grade": course.grade,
            "unit_id": lesson.unit_id, "unit": unit.name if unit else None,
            "topic_id": lesson.topic_id, "topic": topic.name if topic else None,
        }
    except HTTPException:
        curriculum = None
    alerts = db.scalars(select(StudyAlert).where(StudyAlert.session_id == lesson.id).order_by(StudyAlert.created_at)).all()
    return SessionDetail(
        **session_view(db, lesson, settings).model_dump(), plan=snapshot(db, lesson),
        curriculum=curriculum,
        alerts=[AlertView(id=item.id, rule=item.rule, text=ALERTS[item.rule], disposition=item.disposition, created_at=item.created_at)
                for item in alerts],
        counts=counts(db, lesson),
    )


def commit(db: Database) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ya tienes una sesión abierta para esta meta o una fase activa") from None


@router.get("/sessions")
def list_sessions(db: Database, actor: Student, settings: Config) -> list[SessionView]:
    lessons = db.scalars(select(StudySession).where(StudySession.student_id == actor.id).order_by(
        StudySession.scheduled_at.desc(), StudySession.id,
    ).limit(80))
    return [session_view(db, lesson, settings) for lesson in lessons]


@router.post("/sessions", status_code=201, dependencies=origin)
def schedule(data: NewSession, db: Database, actor: Student, settings: Config) -> SessionDetail:
    if data.mode != "demo" or not actor.is_demo:
        raise HTTPException(403, "La intervención requiere autorización institucional y un entorno experimental habilitado")
    goal = goal_for(db, data.goal_id, actor, lock=True)
    previous = db.scalar(select(StudySession).join(StudyEvent).where(
        StudySession.goal_id == goal.id, StudyEvent.request_id == data.request_id, StudyEvent.kind == "scheduled",
    ))
    if previous:
        return detail(db, previous, actor, settings)
    if goal.status in {"completed", "cancelled"}:
        raise HTTPException(409, "Elige una meta pendiente o en progreso")
    course = authorized_course(db, actor, goal.offering_id)
    require_context(db, actor, course.grade_subject_id, goal.unit_id, goal.topic_id)
    lesson = StudySession(
        student_id=actor.id, goal_id=goal.id, plan_revision=goal.revision,
        offering_id=goal.offering_id, unit_id=goal.unit_id, topic_id=goal.topic_id, scheduled_at=goal.scheduled_at,
        mode=data.mode, planning_seconds=settings.study_demo_planning_seconds,
        execution_seconds=settings.study_demo_execution_seconds, reflection_seconds=settings.study_demo_reflection_seconds,
    )
    db.add(lesson)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "Ya hay una sesión abierta para esta meta") from None
    record(db, lesson, data.request_id, "scheduled")
    commit(db)
    return detail(db, lesson, actor, settings)


@router.get("/sessions/{session_id}")
def read_session(session_id: UUID, db: Database, actor: Student, settings: Config) -> SessionDetail:
    return detail(db, owned(db, session_id, actor.id), actor, settings)


@router.get("/sessions/{session_id}/events")
def events(session_id: UUID, db: Database, actor: Student) -> list[EventView]:
    owned(db, session_id, actor.id)
    return [EventView(kind=item.kind, occurred_at=item.occurred_at, details=item.details) for item in db.scalars(
        select(StudyEvent).where(StudyEvent.session_id == session_id).order_by(StudyEvent.occurred_at.desc()).limit(200)
    )]


@router.post("/sessions/{session_id}/actions", dependencies=origin)
def action(session_id: UUID, data: SessionAction, db: Database, actor: Student, settings: Config) -> SessionDetail:
    lesson = owned(db, session_id, actor.id, lock=True)
    kind = data.action
    if seen(db, lesson, data.request_id, kind):
        return detail(db, lesson, actor, settings)
    now = datetime.now(UTC)
    old = lesson.phase
    idle = (now - lesson.last_interaction).total_seconds() if lesson.last_interaction else 0
    times = sample(lesson, now, settings, interaction=(kind != "heartbeat" or data.interacted))
    details: dict = {}
    if kind in {"start", "execute", "subgoal_start", "subgoal_done", "alert"}:
        current_scope(db, lesson, actor)
    if kind == "start" and old == "scheduled":
        lesson.phase, lesson.started_at, lesson.last_interaction = "planning", now, now
    elif kind == "execute" and old == "planning" and not lesson.paused_at:
        if not data.confirmed:
            raise HTTPException(422, "Confirma la meta, la estrategia, los recursos y las submetas")
        goal = goal_for(db, lesson.goal_id, actor, lock=True)
        if goal.status in {"completed", "cancelled"} or not goal.subgoals:
            raise HTTPException(409, "La meta debe estar activa y tener submetas")
        if (goal.offering_id, goal.unit_id, goal.topic_id) != (lesson.offering_id, lesson.unit_id, lesson.topic_id):
            raise HTTPException(409, "Programa una nueva sesión para el contexto actualizado")
        lesson.plan_revision = goal.revision
        lesson.phase = "execution"
        maybe_alert(db, lesson, now, settings, candidate="phase")
    elif kind == "pause" and old in RUNNING_PHASES and not lesson.paused_at:
        if not data.reason:
            raise HTTPException(422, "Selecciona un motivo de pausa")
        lesson.paused_at = now
        details["reason"] = data.reason
    elif kind == "resume" and lesson.paused_at and old in RUNNING_PHASES:
        lesson.paused_at, lesson.last_interaction = None, now
    elif kind == "finish" and old == "execution" and not lesson.paused_at:
        lesson.phase, lesson.ended_at = "reflection_pending", now
    elif kind == "cancel" and old in {"scheduled", *RUNNING_PHASES, "reflection_pending", "reflection"}:
        lesson.phase, lesson.paused_at, lesson.ended_at = "cancelled", None, lesson.ended_at or now
    elif kind == "heartbeat" and old in RUNNING_PHASES and not lesson.paused_at:
        maybe_alert(db, lesson, now, settings, idle_seconds=0 if data.interacted else idle)
    elif kind == "alert" and old == "execution" and not lesson.paused_at and times.remaining_ms:
        maybe_alert(db, lesson, now, settings, candidate="requested")
    elif kind in {"subgoal_start", "subgoal_done"} and old == "execution" and not lesson.paused_at and times.remaining_ms:
        goal = goal_for(db, lesson.goal_id, actor, lock=True)
        subgoal = next((item for item in goal.subgoals if item.id == data.subgoal_id), None)
        if not subgoal or subgoal.done:
            raise HTTPException(404, "Submeta pendiente no disponible")
        if kind == "subgoal_start":
            lesson.active_subgoal_id = subgoal.id
            lesson.subgoal_started_ms = lesson.execution_ms
        else:
            subgoal.done = True
            if lesson.active_subgoal_id == subgoal.id:
                lesson.active_subgoal_id, lesson.subgoal_started_ms = None, None
            save_progress(db, lesson, goal, now)
        details["subgoal_id"] = str(subgoal.id)
    else:
        raise HTTPException(409, "La acción no está disponible en la fase actual")
    if lesson.phase != old:
        details.update(previous=old, phase=lesson.phase)
    record(db, lesson, data.request_id, kind, **details)
    commit(db)
    return detail(db, lesson, actor, settings)


@router.post("/sessions/{session_id}/alerts/{alert_id}", dependencies=origin)
def resolve_alert(session_id: UUID, alert_id: UUID, data: AlertAction, db: Database, actor: Student, settings: Config) -> SessionDetail:
    lesson = owned(db, session_id, actor.id, lock=True)
    item = db.scalar(select(StudyAlert).where(StudyAlert.id == alert_id, StudyAlert.session_id == lesson.id))
    if not item:
        raise HTTPException(404, "Aviso no disponible")
    if not seen(db, lesson, data.request_id, "alert_resolved"):
        if item.disposition != "open":
            raise HTTPException(409, "Este aviso ya se respondió")
        item.disposition, item.resolved_at = data.disposition, datetime.now(UTC)
        record(db, lesson, data.request_id, "alert_resolved", rule=item.rule, disposition=item.disposition)
        commit(db)
    return detail(db, lesson, actor, settings)


@router.post("/sessions/{session_id}/checks/{turn_id}", dependencies=origin)
def record_check(session_id: UUID, turn_id: UUID, data: CheckAction, db: Database, actor: Student, settings: Config) -> SessionDetail:
    lesson = owned(db, session_id, actor.id, lock=True)
    turn = db.scalar(select(TutorTurn).join(Conversation).where(
        Conversation.session_id == lesson.id, TutorTurn.id == turn_id,
        TutorTurn.intent == "verify", TutorTurn.status == "ready",
        (TutorTurn.has_check.is_(True) | TutorTurn.guiding_question.is_not(None)),
    ))
    if not turn:
        raise HTTPException(404, "Comprobación no disponible")
    if not seen(db, lesson, data.request_id, "check_answered"):
        if db.get(Understanding, turn.id):
            raise HTTPException(409, "La comprobación ya tiene una respuesta")
        db.add(Understanding(turn_id=turn.id, outcome=data.outcome))
        record(db, lesson, data.request_id, "check_answered", outcome=data.outcome)
        commit(db)
    return detail(db, lesson, actor, settings)


@router.get("/teacher/sections/{section_id}/sessions")
def teacher_sessions(section_id: UUID, db: Database, actor: Teacher, settings: Config) -> list[GroupSession]:
    allowed = courses(db, actor, section_id)
    if not allowed:
        raise HTTPException(404, "Grupo no disponible")
    rows = db.execute(select(StudySession, UserAccount.code).join(UserAccount).where(
        StudySession.offering_id.in_([item.offering_id for item in allowed]),
    ).order_by(StudySession.scheduled_at.desc()).limit(100))
    result = []
    for lesson, code in rows:
        subgoals = snapshot(db, lesson)["subgoals"]
        stats = counts(db, lesson)
        result.append(GroupSession(
            **session_view(db, lesson, settings).model_dump(), student_code=code,
            attendance="registered" if lesson.started_at else "not_recorded",
            subgoals_done=sum(item["done"] for item in subgoals), subgoals_total=len(subgoals),
            subgoals=[{"title": item["title"], "done": item["done"]} for item in subgoals],
            hints=stats["hints"], technical_incidents=stats["incidents"],
        ))
    return result

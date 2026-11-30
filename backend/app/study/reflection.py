from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select

from app.academics.models import AcademicPeriod, CourseOffering, Section
from app.auth.dependencies import Config, Database
from app.auth.models import AuditEvent
from app.curriculum.models import Material, MaterialVersion
from app.curriculum.routes import accessible_version
from app.planning.routes import GoalInput, GoalView, goal_view, save_goal
from app.study.completion_models import ConsultedMaterial, GoalContinuity, LessonSummary, Reflection, SupportRequest
from app.study.models import StudyEvent, StudySession
from app.study.private import reveal, seal
from app.study.routes import Student, detail, origin, session_view
from app.study.service import current_scope, goal_for, owned, record, seen, snapshot
from app.tutor.policy import SAFETY_REPLIES, safety_status


router = APIRouter(prefix="/study", tags=["Autorreflexión y trayectoria"])
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=520)]
Scale = Annotated[int, Field(ge=1, le=5)]
OPEN_FIELDS = ("learned", "difficulty", "used_strategy", "helpful", "change", "practice", "next_goal")


class ReflectionFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal_attainment: Scale | None = None
    understanding: Scale | None = None
    strategy_usefulness: Scale | None = None
    learned: Text = ""
    difficulty: Text = ""
    used_strategy: Text = ""
    helpful: Text = ""
    change: Text = ""
    practice: Text = ""
    next_goal: Text = ""
    request_support: bool = False
    share_with_teacher: bool = False


class SaveReflection(BaseModel):
    request_id: UUID
    revision: int = Field(ge=0)
    answers: ReflectionFields


class RequestKey(BaseModel):
    request_id: UUID


class NextGoal(RequestKey):
    confirmed: bool
    goal: GoalInput


class Guidance(BaseModel):
    focus: Literal["learning", "difficulty", "strategy", "next_goal"]
    question: Text = ""


class ReflectionView(BaseModel):
    session_id: UUID
    phase: str
    revision: int
    answers: ReflectionFields
    started_at: datetime | None
    submitted_at: datetime | None
    suggested_seconds: int
    observed: dict
    summary: dict | None


class TrajectoryView(BaseModel):
    total: int
    sessions: list[ReflectionView]
    previous: ReflectionView | None
    periods: list[dict]


def reflection_fields(row: Reflection | None, settings: Config) -> ReflectionFields:
    if row is None or row.payload is None:
        return ReflectionFields()
    return ReflectionFields.model_validate(reveal(settings, "reflection", row.session_id, row.payload))


def material_for_session(db: Database, lesson: StudySession, actor, version_id: UUID):
    material, version = accessible_version(db, actor, version_id)
    offering = db.get(CourseOffering, lesson.offering_id)
    if (version.approval != "approved" or material.grade_subject_id != offering.grade_subject_id
            or (lesson.unit_id and material.unit_id != lesson.unit_id)
            or (lesson.topic_id and material.topic_id not in {None, lesson.topic_id})):
        raise HTTPException(404, "Material no disponible para esta sesión")
    return material, version


def factual_summary(db: Database, lesson: StudySession, actor, settings: Config) -> dict:
    data = detail(db, lesson, actor, settings)
    materials = db.execute(
        select(ConsultedMaterial, MaterialVersion, Material)
        .join(MaterialVersion, MaterialVersion.id == ConsultedMaterial.version_id)
        .join(Material, Material.id == MaterialVersion.material_id)
        .where(ConsultedMaterial.session_id == lesson.id).order_by(ConsultedMaterial.viewed_at),
    )
    return {
        "session": session_view(db, lesson, settings).model_dump(mode="json"),
        "plan": data.plan,
        "curriculum": data.model_dump(mode="json")["curriculum"],
        "counts": data.counts,
        "materials": [
            {"id": str(v.id), "title": m.title, "version": v.number, "viewed_at": c.viewed_at.isoformat()}
            for c, v, m in materials
        ],
    }


def overview(db: Database, lesson: StudySession, actor, settings: Config) -> ReflectionView:
    row = db.get(Reflection, lesson.id)
    final = db.get(LessonSummary, lesson.id)
    return ReflectionView(
        session_id=lesson.id, phase=lesson.phase,
        revision=row.revision if row else 0, answers=reflection_fields(row, settings),
        started_at=row.started_at if row else None, submitted_at=row.submitted_at if row else None,
        suggested_seconds=lesson.reflection_seconds,
        observed=final.facts if final else factual_summary(db, lesson, actor, settings),
        summary={"completed_at": final.completed_at} if final else None,
    )


def check_path(db: Database, lesson: StudySession, actor) -> None:
    goal_for(db, lesson.goal_id, actor)
    plan = snapshot(db, lesson)
    events = db.execute(
        select(StudyEvent.kind, StudyEvent.occurred_at).where(
            StudyEvent.session_id == lesson.id, StudyEvent.kind.in_(("start", "execute", "finish")),
        ),
    ).all()
    phases = {kind: occurred for kind, occurred in events}
    if (
        not lesson.started_at or not lesson.ended_at or lesson.execution_ms <= 0 or len(events) != 3
        or not {"start", "execute", "finish"} <= phases.keys()
        or not phases["start"] <= phases["execute"] <= phases["finish"]
        or (plan["offering_id"], plan["unit_id"], plan["topic_id"]) != tuple(
            str(value) if value else None for value in (lesson.offering_id, lesson.unit_id, lesson.topic_id)
        )
        or any(not plan[name] for name in ("title", "strategy", "resources", "criterion", "subgoals"))
    ):
        raise HTTPException(409, "Completa la planificación y registra ejecución antes de cerrar la sesión")


@router.get("/sessions/{session_id}/reflection")
def read_reflection(session_id: UUID, db: Database, actor: Student, settings: Config) -> ReflectionView:
    lesson = owned(db, session_id, actor.id)
    if lesson.phase not in {"reflection_pending", "reflection", "completed", "cancelled"}:
        raise HTTPException(409, "La ficha se habilita después de la ejecución")
    return overview(db, lesson, actor, settings)


@router.post("/sessions/{session_id}/reflection/open", dependencies=origin)
def open_reflection(session_id: UUID, data: RequestKey, db: Database, actor: Student, settings: Config) -> ReflectionView:
    lesson = owned(db, session_id, actor.id, lock=True)
    if lesson.phase == "reflection_pending":
        seen(db, lesson, data.request_id, "reflection_open")
        check_path(db, lesson, actor)
        lesson.phase = "reflection"
        db.add(Reflection(session_id=lesson.id))
        record(db, lesson, data.request_id, "reflection_open", previous="reflection_pending", phase="reflection")
        db.commit()
    elif lesson.phase not in {"reflection", "completed"}:
        raise HTTPException(409, "Termina la ejecución para abrir la ficha")
    return overview(db, lesson, actor, settings)


def store_answers(db: Database, lesson: StudySession, data: SaveReflection, settings: Config, kind: str):
    if seen(db, lesson, data.request_id, kind):
        return None
    row = db.get(Reflection, lesson.id)
    if lesson.phase != "reflection" or not row or row.submitted_at:
        raise HTTPException(409, "Abre una ficha de autorreflexión editable")
    if row.revision != data.revision:
        raise HTTPException(409, "La ficha cambió en otra pestaña. Recupera la última versión guardada.")
    row.revision += 1
    row.updated_at = datetime.now(UTC)
    row.payload = seal(settings, "reflection", row.session_id, data.answers.model_dump())
    record(db, lesson, data.request_id, kind, revision=row.revision)
    return row


@router.put("/sessions/{session_id}/reflection", dependencies=origin)
def draft(session_id: UUID, data: SaveReflection, db: Database, actor: Student, settings: Config) -> ReflectionView:
    lesson = owned(db, session_id, actor.id, lock=True)
    if store_answers(db, lesson, data, settings, "reflection_draft"):
        db.commit()
    return overview(db, lesson, actor, settings)


@router.post("/sessions/{session_id}/reflection/submit", dependencies=origin)
def submit(session_id: UUID, data: SaveReflection, db: Database, actor: Student, settings: Config) -> ReflectionView:
    lesson = owned(db, session_id, actor.id, lock=True)
    if lesson.phase == "completed" and db.get(LessonSummary, lesson.id):
        return overview(db, lesson, actor, settings)
    check_path(db, lesson, actor)
    a = data.answers
    if not all((a.goal_attainment, a.understanding, a.strategy_usefulness, *(getattr(a, key) for key in OPEN_FIELDS))):
        raise HTTPException(422, "Completa las tres valoraciones y las siete respuestas breves")
    row = store_answers(db, lesson, data, settings, "reflection_submit")
    if row:
        row.shared, row.submitted_at = a.share_with_teacher, row.updated_at
        lesson.phase = "completed"
        facts = factual_summary(db, lesson, actor, settings)
        db.add(LessonSummary(session_id=lesson.id, facts=facts, completed_at=row.submitted_at))
        db.flush()
        if a.request_support:
            db.add(SupportRequest(session_id=lesson.id, updated_at=row.submitted_at))
        db.add(AuditEvent(actor_id=actor.id, event="reflection_submitted"))
        db.get(StudyEvent, (lesson.id, data.request_id)).details = {
            "revision": row.revision, "previous": "reflection", "phase": "completed",
        }
        db.commit()
    return overview(db, lesson, actor, settings)


@router.post("/sessions/{session_id}/reflection/guidance", dependencies=origin)
def guidance(session_id: UUID, data: Guidance, db: Database, actor: Student) -> dict:
    lesson = owned(db, session_id, actor.id)
    if lesson.phase != "reflection":
        raise HTTPException(409, "Abre la ficha para pedir orientación")
    prompts = {
        "learning": "¿Qué podrías explicar ahora con un ejemplo propio? Piensa en un paso que antes te costaba.",
        "difficulty": "Elige el momento en que necesitaste ayuda. ¿Qué paso podrías practicar antes de repetirlo?",
        "strategy": "¿Qué hiciste justo antes de avanzar? Describe esa acción y decide cuándo volver a probarla.",
        "next_goal": "¿Qué acción pequeña puedes intentar en la próxima sesión? ¿Cómo sabrás que la lograste?",
    }
    status = safety_status(data.question)
    return {"question": prompts[data.focus] if status == "safe" else SAFETY_REPLIES.get(status, "Consulta a tu docente si necesitas ayuda."), "references": [], "safety": status}


@router.post("/sessions/{session_id}/materials/{version_id}", status_code=204, dependencies=origin)
def consult(session_id: UUID, version_id: UUID, db: Database, actor: Student) -> None:
    lesson = owned(db, session_id, actor.id, lock=True)
    if lesson.phase not in {"planning", "execution", "reflection_pending", "reflection"}:
        raise HTTPException(409, "El registro de consultas se cierra con la sesión")
    material_for_session(db, lesson, actor, version_id)
    if not db.get(ConsultedMaterial, (session_id, version_id)):
        db.add(ConsultedMaterial(session_id=session_id, version_id=version_id))
        db.commit()


@router.get("/trajectory")
def trajectory(
    db: Database, actor: Student, settings: Config, offering_id: UUID | None = None,
    unit_id: UUID | None = None, period_id: UUID | None = None,
    phase: Literal["scheduled", "planning", "execution", "reflection_pending", "reflection", "completed", "cancelled"] | None = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
) -> TrajectoryView:
    query = select(StudySession).where(StudySession.student_id == actor.id)
    previous = db.scalar(query.join(LessonSummary, LessonSummary.session_id == StudySession.id).order_by(LessonSummary.completed_at.desc()).limit(1))
    periods = db.execute(select(AcademicPeriod.id, AcademicPeriod.name).select_from(StudySession).join(
        CourseOffering, CourseOffering.id == StudySession.offering_id,
    ).join(Section, Section.id == CourseOffering.section_id).join(AcademicPeriod, AcademicPeriod.id == Section.period_id)
        .where(StudySession.student_id == actor.id).distinct().order_by(AcademicPeriod.name)).all()
    if offering_id:
        query = query.where(StudySession.offering_id == offering_id)
    if unit_id:
        query = query.where(StudySession.unit_id == unit_id)
    if period_id:
        query = query.join(CourseOffering, CourseOffering.id == StudySession.offering_id).join(Section, Section.id == CourseOffering.section_id).where(Section.period_id == period_id)
    if phase:
        query = query.where(StudySession.phase == phase)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    lessons = db.scalars(query.order_by(StudySession.scheduled_at.desc(), StudySession.id).offset((page-1)*12).limit(12)).all()
    return TrajectoryView(total=total, sessions=[overview(db, item, actor, settings) for item in lessons],
                          previous=overview(db, previous, actor, settings) if previous else None,
                          periods=[{"id": key, "name": name} for key, name in periods])


@router.post("/sessions/{session_id}/next-goal", status_code=201, dependencies=origin)
def next_goal(session_id: UUID, data: NextGoal, db: Database, actor: Student) -> GoalView:
    lesson = owned(db, session_id, actor.id, lock=True)
    if seen(db, lesson, data.request_id, "next_goal"):
        event = db.get(StudyEvent, (lesson.id, data.request_id))
        return goal_view(db, goal_for(db, UUID(event.details["goal_id"]), actor))
    if not data.confirmed or not db.get(LessonSummary, lesson.id):
        raise HTTPException(409, "Confirma una nueva meta desde una reflexión presentada")
    if data.goal.status != "pending" or data.goal.scheduled_at <= datetime.now(UTC):
        raise HTTPException(422, "Elige una fecha futura y crea la meta como pendiente")
    view = save_goal(db, actor, data.goal, commit=False)
    db.flush()
    db.add(GoalContinuity(goal_id=view.id, session_id=lesson.id))
    record(db, lesson, data.request_id, "next_goal", goal_id=str(view.id))
    db.commit()
    return view

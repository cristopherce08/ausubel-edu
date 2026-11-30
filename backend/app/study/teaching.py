from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select

from app.academics.access import courses
from app.academics.models import Enrollment
from app.auth.dependencies import Config, Database
from app.auth.models import AuditEvent, UserAccount
from app.study.completion_models import ProtocolIncident, Reflection, SupportRequest, TeacherNote, TeacherNoteRevision
from app.study.models import StudyEvent, StudySession
from app.study.private import reveal, seal
from app.study.reflection import material_for_session, reflection_fields
from app.study.routes import Teacher, counts, origin, session_view
from app.study.service import snapshot


router = APIRouter(prefix="/study/teacher", tags=["Seguimiento docente"])
NoteText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=700)]


class Observation(BaseModel):
    request_id: UUID
    kind: Literal["observation", "recommendation", "material", "practice", "follow_up"]
    text: NoteText
    material_id: UUID | None = None


class Revision(BaseModel):
    revision: int = Field(ge=1)
    text: NoteText


class Incident(BaseModel):
    request_id: UUID
    kind: Literal["technical", "interruption"]
    text: NoteText


class SupportUpdate(BaseModel):
    status: Literal["in_review", "addressed"]


def teaching_scope(db: Database, actor: UserAccount, section_id: UUID | None = None):
    scope = courses(db, actor, section_id)
    if section_id and not scope:
        raise HTTPException(404, "Grupo no disponible")
    return scope


def teacher_lesson(db: Database, actor: UserAccount, session_id: UUID, *, lock: bool = False) -> StudySession:
    scope = {item.offering_id: item.section_id for item in teaching_scope(db, actor)}
    query = select(StudySession).where(StudySession.id == session_id, StudySession.offering_id.in_(scope))
    lesson = db.scalar(query.with_for_update() if lock else query)
    if lesson is None or not enrolled(db, scope[lesson.offering_id], lesson.student_id):
        raise HTTPException(404, "Sesión no disponible")
    return lesson


def enrolled(db: Database, section_id: UUID, student_id: UUID):
    return db.scalar(select(UserAccount).join(Enrollment, Enrollment.student_id == UserAccount.id).where(
        Enrollment.section_id == section_id, Enrollment.student_id == student_id, Enrollment.active,
        UserAccount.role_key == "student", UserAccount.is_demo,
    ))


def row_view(db: Database, lesson: StudySession, code: str, settings: Config) -> dict:
    subgoals = snapshot(db, lesson)["subgoals"]
    stats = counts(db, lesson)
    support = db.get(SupportRequest, lesson.id)
    incidents = db.scalar(select(func.count()).select_from(ProtocolIncident).where(ProtocolIncident.session_id == lesson.id))
    return {
        **session_view(db, lesson, settings).model_dump(mode="json"), "student_code": code,
        "student_id": lesson.student_id, "offering_id": lesson.offering_id, "subgoals": subgoals,
        "done": sum(step["done"] for step in subgoals), "hints": stats["hints_given"],
        "technical_incidents": stats["incidents"], "reported_incidents": incidents,
        "support": support.status if support else None, "observation_count": db.scalar(
            select(func.count()).select_from(TeacherNote).where(TeacherNote.session_id == lesson.id),
        ),
    }


@router.get("/overview")
def group_list(db: Database, actor: Teacher) -> list[dict]:
    return [item.model_dump(mode="json") for item in teaching_scope(db, actor)]


@router.get("/sections/{section_id}/overview")
def group_overview(
    section_id: UUID, db: Database, actor: Teacher, settings: Config, offering_id: UUID | None = None,
    search: Annotated[str, Query(max_length=32)] = "", phase: Annotated[str, Query(max_length=24)] = "",
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
) -> dict:
    scope = teaching_scope(db, actor, section_id)
    ids = {item.offering_id for item in scope}
    if offering_id and offering_id not in ids:
        raise HTTPException(404, "Asignatura no disponible")
    query = select(StudySession, UserAccount).join(UserAccount, UserAccount.id == StudySession.student_id).join(
        Enrollment, Enrollment.student_id == StudySession.student_id,
    ).where(StudySession.offering_id.in_([offering_id] if offering_id else ids), Enrollment.section_id == section_id,
            Enrollment.active, UserAccount.is_demo)
    if search:
        query = query.where(func.strpos(UserAccount.code, search.upper()) > 0)
    grouped = query.with_only_columns(StudySession.phase).subquery()
    states = dict(db.execute(select(grouped.c.phase, func.count()).group_by(grouped.c.phase)).all())
    if phase:
        query = query.where(StudySession.phase == phase)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    results = db.execute(query.order_by(StudySession.scheduled_at.desc(), StudySession.id).offset((page-1)*15).limit(15))
    return {"total": total, "states": states, "sessions": [row_view(db, row, user.code, settings) for row, user in results]}


def note_view(db: Database, note: TeacherNote, settings: Config) -> dict:
    revisions = db.scalars(select(TeacherNoteRevision).where(
        TeacherNoteRevision.note_id == note.id,
    ).order_by(TeacherNoteRevision.revision.desc()))
    return {
        "id": note.id, "kind": note.kind, "author": db.get(UserAccount, note.author_id).code,
        "material_id": note.material_id, "created_at": note.created_at,
        "revisions": [
            {"revision": row.revision, "updated_at": row.updated_at,
             "text": reveal(settings, "observation", f"{note.id}:{row.revision}", row.payload)["text"]}
            for row in revisions
        ],
    }


def session_followup(db: Database, lesson: StudySession, code: str, settings: Config) -> dict:
    row = db.get(Reflection, lesson.id)
    authorized = reflection_fields(row, settings) if row and row.submitted_at and row.shared else None
    notes = db.scalars(select(TeacherNote).where(TeacherNote.session_id == lesson.id).order_by(TeacherNote.created_at.desc()))
    incidents = db.scalars(select(ProtocolIncident).where(
        ProtocolIncident.session_id == lesson.id,
    ).order_by(ProtocolIncident.created_at.desc()))
    phases = db.execute(select(StudyEvent.kind, StudyEvent.occurred_at).where(
        StudyEvent.session_id == lesson.id,
        StudyEvent.kind.in_(("start", "execute", "finish", "reflection_open", "reflection_submit", "pause", "resume", "cancel")),
    ).order_by(StudyEvent.occurred_at))
    plan = snapshot(db, lesson)
    return {
        **row_view(db, lesson, code, settings), "strategy": plan["strategy"], "criterion": plan["criterion"],
        "phases": [{"kind": kind, "at": at} for kind, at in phases],
        "reflection": authorized.model_dump(exclude={"share_with_teacher", "request_support"}) if authorized else None,
        "observations": [note_view(db, item, settings) for item in notes],
        "incidents": [{"id": item.id, "kind": item.kind, "at": item.created_at,
                       "text": reveal(settings, "incident", item.id, item.payload)["text"]} for item in incidents],
    }


@router.get("/sections/{section_id}/students/{student_id}/timeline")
def timeline(
    section_id: UUID, student_id: UUID, db: Database, actor: Teacher, settings: Config,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
) -> dict:
    allowed = teaching_scope(db, actor, section_id)
    user = enrolled(db, section_id, student_id)
    if not user:
        raise HTTPException(404, "Estudiante no disponible")
    query = select(StudySession).where(
        StudySession.student_id == student_id, StudySession.offering_id.in_([item.offering_id for item in allowed]),
    )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    lessons = db.scalars(query.order_by(StudySession.scheduled_at.desc(), StudySession.id).offset((page-1)*10).limit(10)).all()
    response = {"student_code": user.code, "total": total,
                "sessions": [session_followup(db, lesson, user.code, settings) for lesson in lessons]}
    db.add(AuditEvent(actor_id=actor.id, event="teacher_timeline_read"))
    db.commit()
    return response


def add_revision(db: Database, note: TeacherNote, revision: int, text: str, settings: Config) -> None:
    db.add(TeacherNoteRevision(note_id=note.id, revision=revision,
                               payload=seal(settings, "observation", f"{note.id}:{revision}", {"text": text})))


@router.post("/sessions/{session_id}/observations", status_code=201, dependencies=origin)
def observe(session_id: UUID, data: Observation, db: Database, actor: Teacher, settings: Config) -> dict:
    lesson = teacher_lesson(db, actor, session_id, lock=True)
    old = db.get(TeacherNote, data.request_id)
    if old:
        if (old.author_id, old.session_id) != (actor.id, session_id):
            raise HTTPException(409, "Solicitud ya registrada")
        return note_view(db, old, settings)
    if (data.kind == "material") != bool(data.material_id):
        raise HTTPException(422, "Selecciona un material autorizado para la recomendación documental")
    if data.material_id:
        material_for_session(db, lesson, actor, data.material_id)
    note = TeacherNote(id=data.request_id, session_id=session_id, author_id=actor.id, kind=data.kind, material_id=data.material_id)
    db.add(note)
    db.flush()
    add_revision(db, note, 1, data.text, settings)
    db.add(AuditEvent(actor_id=actor.id, event="teacher_observation_created"))
    db.commit()
    return note_view(db, note, settings)


@router.put("/sessions/{session_id}/observations/{note_id}", dependencies=origin)
def edit_observation(session_id: UUID, note_id: UUID, data: Revision, db: Database, actor: Teacher, settings: Config) -> dict:
    teacher_lesson(db, actor, session_id, lock=True)
    note = db.get(TeacherNote, note_id)
    if not note or (note.author_id, note.session_id) != (actor.id, session_id):
        raise HTTPException(404, "Observación no disponible")
    latest = db.scalar(select(func.max(TeacherNoteRevision.revision)).where(TeacherNoteRevision.note_id == note.id))
    if latest != data.revision:
        raise HTTPException(409, "La observación tiene una revisión más reciente")
    add_revision(db, note, latest + 1, data.text, settings)
    db.add(AuditEvent(actor_id=actor.id, event="teacher_observation_revised"))
    db.commit()
    return note_view(db, note, settings)


def add_incident(db: Database, session_id: UUID, actor: UserAccount, settings: Config,
                 kind: str, text: str, key: UUID | None = None) -> UUID:
    key = key or uuid4()
    old = db.get(ProtocolIncident, key)
    if old:
        if (old.session_id, old.author_id, old.kind) != (session_id, actor.id, kind):
            raise HTTPException(409, "Solicitud ya registrada")
        return key
    db.add(ProtocolIncident(id=key, session_id=session_id, author_id=actor.id, kind=kind,
                            payload=seal(settings, "incident", key, {"text": text})))
    db.add(AuditEvent(actor_id=actor.id, event="protocol_incident_created"))
    db.commit()
    return key


@router.post("/sessions/{session_id}/incidents", status_code=201, dependencies=origin)
def incident(session_id: UUID, data: Incident, db: Database, actor: Teacher, settings: Config) -> dict:
    teacher_lesson(db, actor, session_id, lock=True)
    return {"id": add_incident(db, session_id, actor, settings, data.kind, data.text, data.request_id)}


@router.put("/sessions/{session_id}/support", dependencies=origin)
def update_support(session_id: UUID, data: SupportUpdate, db: Database, actor: Teacher) -> dict:
    teacher_lesson(db, actor, session_id, lock=True)
    item = db.get(SupportRequest, session_id)
    if not item:
        raise HTTPException(404, "Solicitud de acompañamiento no disponible")
    item.status, item.handled_by, item.updated_at = data.status, actor.id, datetime.now(UTC)
    db.add(AuditEvent(actor_id=actor.id, event="support_reviewed"))
    db.commit()
    return {"status": item.status}

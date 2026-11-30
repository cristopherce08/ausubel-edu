from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints
from sqlalchemy import select

from app.academics.access import courses, require_context
from app.academics.models import AcademicPeriod, CourseOffering, Enrollment, Grade, Section, TeachingAssignment
from app.auth.dependencies import Config, Database, require_permission
from app.auth.models import AuditEvent, UserAccount
from app.curriculum.models import Material, MaterialVersion
from app.planning.routes import LIMA
from app.study.completion_models import AttendanceReview, Intervention, ProgramSlot
from app.study.models import StudySession
from app.study.private import reveal, seal
from app.study.routes import Teacher, origin
from app.study.teaching import NoteText, add_incident, enrolled, teaching_scope


router = APIRouter(prefix="/study", tags=["Calendario y asistencia"])
Operator = Annotated[UserAccount, Depends(require_permission("study:program"))]
AttendanceStatus = Literal["present", "absent", "interrupted", "incomplete", "technical", "pending"]


class ProgramInput(BaseModel):
    section_id: UUID
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=100)]


class CalendarEntry(BaseModel):
    number: int = Field(ge=1, le=12)
    offering_id: UUID
    unit_id: UUID
    topic_id: UUID | None = None
    teacher_id: UUID
    version_id: UUID
    scheduled_at: AwareDatetime


class CalendarInput(BaseModel):
    slots: list[CalendarEntry] = Field(min_length=12, max_length=12)


class ProgramState(BaseModel):
    status: Literal["ready", "archived"]


class SlotState(BaseModel):
    status: Literal["scheduled", "held", "cancelled"]


class ReviewInput(BaseModel):
    revision: int = Field(ge=0)
    status: AttendanceStatus
    session_id: UUID | None = None
    text: NoteText


class ExceptionInput(BaseModel):
    request_id: UUID
    text: NoteText


def program_view(db: Database, program: Intervention) -> dict:
    section = db.get(Section, program.section_id)
    return {
        "id": program.id, "section_id": program.section_id, "section": section.name,
        "title": program.title, "status": program.status, "mode": "demo",
        "protocol": {"target_students": 30, "weeks": 6, "slots": 12, "duration": 45, "minimum_present": 10},
    }


def slot_view(row: ProgramSlot) -> dict:
    return {key: getattr(row, key) for key in (
        "id", "program_id", "number", "offering_id", "unit_id", "topic_id", "teacher_id",
        "version_id", "scheduled_at", "duration", "status",
    )}


def checked_program(db: Database, program_id: UUID, lock: bool = False) -> Intervention:
    query = select(Intervention).where(Intervention.id == program_id)
    row = db.scalar(query.with_for_update() if lock else query)
    if not row:
        raise HTTPException(404, "Programa no disponible")
    return row


def slots_for(db: Database, program_id: UUID):
    return db.scalars(select(ProgramSlot).where(ProgramSlot.program_id == program_id).order_by(ProgramSlot.number)).all()


@router.get("/programs/options")
def options(db: Database, actor: Operator, section_id: UUID | None = None) -> dict:
    course_list = [
        item for item in courses(db, actor, section_id)
        if db.get(Grade, db.get(Section, item.section_id).grade_id).ordinal == 4
    ]
    offers = {item.offering_id: item for item in course_list}
    assignments = db.execute(select(TeachingAssignment.offering_id, UserAccount.id, UserAccount.code).join(
        UserAccount, UserAccount.id == TeachingAssignment.teacher_id,
    ).where(TeachingAssignment.active, TeachingAssignment.offering_id.in_(offers), UserAccount.is_active,
            UserAccount.is_demo, UserAccount.role_key == "teacher"))
    library = db.execute(select(Material, MaterialVersion).join(MaterialVersion).where(
        Material.grade_subject_id.in_({item.grade_subject_id for item in course_list}), MaterialVersion.approval == "approved",
    ))
    return {
        "courses": course_list,
        "teachers": [{"offering_id": offer, "id": who, "code": code} for offer, who, code in assignments],
        "materials": [
            {"id": row.id, "title": material.title, "context_id": material.grade_subject_id, "unit_id": material.unit_id,
             "topic_id": material.topic_id, "version": row.number} for material, row in library
        ],
    }


@router.get("/programs")
def programs(db: Database, actor: Operator) -> list[dict]:
    return [program_view(db, row) for row in db.scalars(select(Intervention).order_by(Intervention.created_at.desc()).limit(80))]


@router.post("/programs", status_code=201, dependencies=origin)
def make_program(data: ProgramInput, db: Database, actor: Operator) -> dict:
    section = db.get(Section, data.section_id)
    if not actor.is_demo or not section or not section.active or db.get(Grade, section.grade_id).ordinal != 4:
        raise HTTPException(422, "Selecciona un grupo sintético activo de cuarto de secundaria")
    has_real = db.scalar(select(Enrollment.id).join(UserAccount, UserAccount.id == Enrollment.student_id).where(
        Enrollment.section_id == section.id, Enrollment.active, UserAccount.is_demo.is_(False),
    ).limit(1))
    if has_real:
        raise HTTPException(403, "La intervención real aún no está habilitada")
    row = Intervention(section_id=section.id, owner_id=actor.id, title=data.title)
    db.add(row)
    db.add(AuditEvent(actor_id=actor.id, event="demo_program_created"))
    db.commit()
    return program_view(db, row)


@router.get("/programs/{program_id}")
def program_detail(program_id: UUID, db: Database, actor: Operator) -> dict:
    row = checked_program(db, program_id)
    return {**program_view(db, row), "slots": [slot_view(item) for item in slots_for(db, program_id)]}


def validate_entry(db: Database, program: Intervention, data: CalendarEntry, actor: UserAccount) -> None:
    offering = db.get(CourseOffering, data.offering_id)
    if not offering or offering.section_id != program.section_id or not offering.active:
        raise HTTPException(422, "La asignatura debe estar activa en el grupo del programa")
    require_context(db, actor, offering.grade_subject_id, data.unit_id, data.topic_id)
    teacher = db.get(UserAccount, data.teacher_id)
    if not teacher or teacher.role_key != "teacher" or not teacher.is_active or not teacher.is_demo or not db.scalar(select(TeachingAssignment.id).where(
        TeachingAssignment.offering_id == offering.id, TeachingAssignment.teacher_id == teacher.id,
        TeachingAssignment.active,
    )):
        raise HTTPException(422, "El docente debe tener una asignación activa para el curso")
    version = db.get(MaterialVersion, data.version_id)
    material = db.get(Material, version.material_id) if version else None
    if (not version or version.approval != "approved" or material.grade_subject_id != offering.grade_subject_id
            or material.unit_id != data.unit_id or (data.topic_id and material.topic_id not in {None, data.topic_id})):
        raise HTTPException(422, "Selecciona una versión aprobada del contexto de la sesión")
    period = db.get(AcademicPeriod, db.get(Section, program.section_id).period_id)
    if not period.active or not period.starts_on <= data.scheduled_at.astimezone(LIMA).date() <= period.ends_on:
        raise HTTPException(422, "La sesión debe caer dentro del periodo académico")


@router.put("/programs/{program_id}/calendar", dependencies=origin)
def calendar(program_id: UUID, data: CalendarInput, db: Database, actor: Operator) -> dict:
    row = checked_program(db, program_id, lock=True)
    if row.status != "draft":
        raise HTTPException(409, "Edita el calendario antes de preparar el programa")
    entries = sorted(data.slots, key=lambda item: item.number)
    dates = [item.scheduled_at.astimezone(LIMA).date() for item in entries]
    monday = dates[0] - timedelta(days=dates[0].weekday())
    observed_weeks = [(day - monday).days // 7 for day in dates]
    if [item.number for item in entries] != list(range(1, 13)) or sorted(set(dates)) != dates or observed_weeks != [
        week for week in range(6) for _ in range(2)
    ]:
        raise HTTPException(422, "Programa dos días distintos por semana durante seis semanas consecutivas")
    existing = {item.number: item for item in slots_for(db, row.id)}
    for entry in entries:
        validate_entry(db, row, entry, actor)
        slot = existing.get(entry.number)
        if slot:
            for key, value in entry.model_dump().items():
                setattr(slot, key, value)
        else:
            db.add(ProgramSlot(program_id=row.id, **entry.model_dump()))
    db.add(AuditEvent(actor_id=actor.id, event="demo_calendar_saved"))
    db.commit()
    return program_detail(program_id, db, actor)


@router.put("/programs/{program_id}/state", dependencies=origin)
def program_state(program_id: UUID, data: ProgramState, db: Database, actor: Operator) -> dict:
    row = checked_program(db, program_id, lock=True)
    if row.status == data.status:
        return program_detail(program_id, db, actor)
    if row.status == "archived" or (data.status == "ready" and len(slots_for(db, row.id)) != 12):
        raise HTTPException(409, "Completa las doce fechas antes de preparar el programa")
    if data.status == "ready":
        for slot in slots_for(db, row.id):
            entry = CalendarEntry.model_validate(slot, from_attributes=True)
            validate_entry(db, row, entry, actor)
    row.status = data.status
    db.add(AuditEvent(actor_id=actor.id, event="demo_program_state_changed"))
    db.commit()
    return program_detail(program_id, db, actor)


@router.put("/programs/{program_id}/slots/{number}/state", dependencies=origin)
def slot_state(program_id: UUID, number: int, data: SlotState, db: Database, actor: Operator) -> dict:
    program = checked_program(db, program_id, lock=True)
    slot = db.scalar(select(ProgramSlot).where(ProgramSlot.program_id == program_id, ProgramSlot.number == number).with_for_update())
    if not slot or program.status != "ready":
        raise HTTPException(404, "Sesión programada no disponible")
    if slot.status == data.status:
        return slot_view(slot)
    if slot.status != "scheduled" or data.status == "scheduled":
        raise HTTPException(409, "La sesión programada ya tiene un estado definitivo")
    slot.status = data.status
    db.add(AuditEvent(actor_id=actor.id, event="demo_slot_state_changed"))
    db.commit()
    return slot_view(slot)


@router.get("/teacher/sections/{section_id}/calendar")
def teacher_calendar(section_id: UUID, db: Database, actor: Teacher) -> list[dict]:
    scope = [value.offering_id for value in teaching_scope(db, actor, section_id)]
    rows = db.execute(select(ProgramSlot, Intervention).join(Intervention).where(
        Intervention.section_id == section_id, Intervention.status.in_(("ready", "archived")),
        ProgramSlot.offering_id.in_(scope),
    ).order_by(ProgramSlot.scheduled_at.desc()).limit(120))
    return [{**slot_view(slot), "title": program.title} for slot, program in rows]


def review_scope(db: Database, slot_id: UUID, actor: UserAccount, lock: bool = False):
    query = select(ProgramSlot).where(ProgramSlot.id == slot_id)
    slot = db.scalar(query.with_for_update() if lock else query)
    if not slot:
        raise HTTPException(404, "Sesión programada no disponible")
    program = db.get(Intervention, slot.program_id)
    if program.status not in {"ready", "archived"} or slot.offering_id not in {item.offering_id for item in courses(db, actor, program.section_id)}:
        raise HTTPException(404, "Sesión programada no disponible")
    return slot, program


def review_message(row: AttendanceReview, settings: Config) -> dict:
    return {
        "revision": row.revision, "status": row.status, "session_id": row.session_id, "at": row.reviewed_at,
        "text": reveal(settings, "attendance", f"{row.slot_id}:{row.student_id}:{row.revision}", row.payload)["text"],
    }


@router.get("/teacher/slots/{slot_id}/attendance")
def roster(slot_id: UUID, db: Database, actor: Teacher, settings: Config) -> dict:
    slot, program = review_scope(db, slot_id, actor)
    students = db.scalars(select(UserAccount).join(Enrollment, Enrollment.student_id == UserAccount.id).where(
        Enrollment.section_id == program.section_id, Enrollment.active, UserAccount.is_demo, UserAccount.role_key == "student",
    ).order_by(UserAccount.code)).all()
    scope = {item.offering_id for item in courses(db, actor, program.section_id)}
    permitted = [item.id for item in slots_for(db, program.id) if item.offering_id in scope]
    reviews = db.scalars(select(AttendanceReview).where(AttendanceReview.slot_id.in_(permitted)).order_by(
        AttendanceReview.revision.desc(),
    )).all()
    current = {}
    histories = {}
    for row in reviews:
        current.setdefault((row.slot_id, row.student_id), row)
        if row.slot_id == slot.id:
            histories.setdefault(row.student_id, []).append(review_message(row, settings))
    student_ids = [item.id for item in students]
    options = db.scalars(select(StudySession).where(
        StudySession.student_id.in_(student_ids), StudySession.offering_id == slot.offering_id, StudySession.mode == "demo",
    ).order_by(StudySession.scheduled_at.desc()).limit(250)).all()
    slot_weeks = {item.id: (item.number - 1) // 2 + 1 for item in slots_for(db, program.id)}
    week_totals = [{"week": week, "present": 0, "reviewed": 0} for week in range(1, 7)]
    for (slot_key, student_key), entry in current.items():
        if student_key in student_ids and entry.status != "pending":
            week = week_totals[slot_weeks[slot_key] - 1]
            week["reviewed"] += 1
            week["present"] += entry.status == "present"
    return {
        "slot": slot_view(slot), "coverage": len(permitted), "weeks": week_totals, "students": [
            {
                "id": student.id, "code": student.code, "history": histories.get(student.id, []),
                "present": sum(current[key].status == "present" for key in current if key[1] == student.id),
                "criterion_available": len(permitted) == 12,
                "sessions": [{"id": lesson.id, "phase": lesson.phase, "scheduled_at": lesson.scheduled_at}
                             for lesson in options if lesson.student_id == student.id],
            } for student in students
        ],
    }


@router.put("/teacher/slots/{slot_id}/attendance/{student_id}", dependencies=origin)
def review(slot_id: UUID, student_id: UUID, data: ReviewInput, db: Database, actor: Teacher, settings: Config) -> dict:
    slot, program = review_scope(db, slot_id, actor, lock=True)
    if program.status != "ready" or slot.status != "held":
        raise HTTPException(409, "Marca la sesión programada como realizada antes de revisar la asistencia")
    if not enrolled(db, program.section_id, student_id):
        raise HTTPException(404, "Estudiante no disponible en este grupo")
    db.execute(select(UserAccount.id).where(UserAccount.id == student_id).with_for_update())
    previous = db.scalar(select(AttendanceReview).where(
        AttendanceReview.slot_id == slot_id, AttendanceReview.student_id == student_id,
    ).order_by(AttendanceReview.revision.desc()).limit(1))
    if data.revision != (previous.revision if previous else 0):
        raise HTTPException(409, "La revisión de asistencia cambió. Actualiza la lista.")
    if data.session_id:
        lesson = db.get(StudySession, data.session_id)
        if not lesson or (lesson.student_id, lesson.offering_id, lesson.mode) != (student_id, slot.offering_id, "demo"):
            raise HTTPException(404, "La evidencia no corresponde al estudiante y curso")
        if db.scalar(select(AttendanceReview.slot_id).join(ProgramSlot).where(
            ProgramSlot.program_id == program.id, AttendanceReview.session_id == lesson.id,
            AttendanceReview.slot_id != slot.id,
        ).limit(1)):
            raise HTTPException(409, "La evidencia ya está vinculada a otra fecha del programa")
    revision = data.revision + 1
    row = AttendanceReview(
        slot_id=slot_id, student_id=student_id, revision=revision, teacher_id=actor.id,
        status=data.status, session_id=data.session_id,
        payload=seal(settings, "attendance", f"{slot_id}:{student_id}:{revision}", {"text": data.text}),
    )
    db.add(row)
    db.add(AuditEvent(actor_id=actor.id, event="attendance_reviewed"))
    db.commit()
    return review_message(row, settings)


@router.post("/programs/sessions/{session_id}/exceptions", status_code=201, dependencies=origin)
def exception(session_id: UUID, data: ExceptionInput, db: Database, actor: Operator, settings: Config) -> dict:
    lesson = db.scalar(select(StudySession).where(StudySession.id == session_id, StudySession.mode == "demo").with_for_update())
    if not lesson or not db.get(UserAccount, lesson.student_id).is_demo:
        raise HTTPException(404, "Sesión de demostración no disponible")
    return {"id": add_incident(db, session_id, actor, settings, "exception", data.text, data.request_id)}

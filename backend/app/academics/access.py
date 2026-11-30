from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.academics.models import (
    AcademicPeriod, CourseOffering, EducationLevel, Enrollment, Grade, GradeSubject,
    Section, Subject, TeachingAssignment, Topic, Unit,
)
from app.auth.models import UserAccount


class Course(BaseModel):
    offering_id: UUID
    grade_subject_id: UUID
    subject: str
    grade: str
    section: str
    period: str
    section_id: UUID


class NamedItem(BaseModel):
    id: UUID
    name: str


class UnitView(NamedItem):
    topics: list[NamedItem]


class CurriculumContext(BaseModel):
    id: UUID
    grade_id: UUID
    subject_id: UUID
    subject: str
    grade: str
    units: list[UnitView]


def courses(db: Session, user: UserAccount, section_id: UUID | None = None) -> list[Course]:
    query = (
        select(CourseOffering.id, GradeSubject.id, Subject.name, Grade.name, Section.name, AcademicPeriod.name, Section.id)
        .select_from(CourseOffering)
        .join(Section, Section.id == CourseOffering.section_id)
        .join(AcademicPeriod, AcademicPeriod.id == Section.period_id)
        .join(Grade, Grade.id == Section.grade_id)
        .join(EducationLevel, EducationLevel.id == Grade.level_id)
        .join(GradeSubject, GradeSubject.id == CourseOffering.grade_subject_id)
        .join(Subject, Subject.id == GradeSubject.subject_id)
        .where(
            CourseOffering.active, Section.active, AcademicPeriod.active, Grade.active,
            EducationLevel.active, GradeSubject.active, Subject.active,
        )
        .order_by(Subject.name, Grade.ordinal, Section.name, AcademicPeriod.starts_on)
    )
    if user.role_key == "student":
        query = query.join(Enrollment, and_(
            Enrollment.section_id == Section.id, Enrollment.student_id == user.id, Enrollment.active,
        ))
    elif user.role_key == "teacher":
        query = query.join(TeachingAssignment, and_(
            TeachingAssignment.offering_id == CourseOffering.id,
            TeachingAssignment.teacher_id == user.id, TeachingAssignment.active,
        ))
    if section_id is not None:
        query = query.where(Section.id == section_id)
    return [
        Course(offering_id=offering, grade_subject_id=curriculum, subject=subject, grade=grade,
               section=section, period=period, section_id=section_key)
        for offering, curriculum, subject, grade, section, period, section_key in db.execute(query)
    ]


def contexts(db: Session, user: UserAccount) -> list[CurriculumContext]:
    query = (
        select(GradeSubject, Subject.name, Grade.name)
        .join(Subject, Subject.id == GradeSubject.subject_id)
        .join(Grade, Grade.id == GradeSubject.grade_id)
        .join(EducationLevel, EducationLevel.id == Grade.level_id)
        .where(GradeSubject.active, Subject.active, Grade.active, EducationLevel.active)
        .order_by(Subject.name, Grade.ordinal)
    )
    if user.role_key in {"teacher", "student"}:
        query = query.where(GradeSubject.id.in_({course.grade_subject_id for course in courses(db, user)}))
    entries = db.execute(query).all()
    units = db.scalars(
        select(Unit).where(Unit.grade_subject_id.in_([row[0].id for row in entries]), Unit.active).order_by(Unit.name)
    ).all()
    topics = db.scalars(select(Topic).where(Topic.unit_id.in_([unit.id for unit in units]), Topic.active).order_by(Topic.name))
    grouped_topics: dict[UUID, list[NamedItem]] = {}
    for topic in topics:
        grouped_topics.setdefault(topic.unit_id, []).append(NamedItem(id=topic.id, name=topic.name))
    grouped_units: dict[UUID, list[UnitView]] = {}
    for unit in units:
        grouped_units.setdefault(unit.grade_subject_id, []).append(
            UnitView(id=unit.id, name=unit.name, topics=grouped_topics.get(unit.id, []))
        )
    return [
        CurriculumContext(
            id=row.id, grade_id=row.grade_id, subject_id=row.subject_id, subject=subject, grade=grade,
            units=grouped_units.get(row.id, []),
        )
        for row, subject, grade in entries
    ]


def require_context(
    db: Session, user: UserAccount, curriculum_id: UUID,
    unit_id: UUID | None = None, topic_id: UUID | None = None,
) -> CurriculumContext:
    context = next((item for item in contexts(db, user) if item.id == curriculum_id), None)
    if context is None:
        raise HTTPException(404, "Contexto curricular no disponible")
    unit = next((item for item in context.units if item.id == unit_id), None)
    if (unit_id and not unit) or (topic_id and (not unit or all(item.id != topic_id for item in unit.topics))):
        raise HTTPException(422, "La unidad o el tema no pertenecen al contexto curricular")
    return context

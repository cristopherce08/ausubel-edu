from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.academics.models import (
    AcademicPeriod, CourseOffering, EducationLevel, Enrollment,
    Grade, GradeSubject, Section, Subject, TeachingAssignment, Topic, Unit,
)


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: bool = True


class NamedInput(RecordInput):
    name: Name


class PeriodInput(NamedInput):
    starts_on: date
    ends_on: date


class GradeInput(NamedInput):
    level_id: UUID
    ordinal: int = Field(ge=1, le=20)


class SectionInput(NamedInput):
    period_id: UUID
    grade_id: UUID


class GradeSubjectInput(RecordInput):
    grade_id: UUID
    subject_id: UUID


class OfferingInput(RecordInput):
    section_id: UUID
    grade_subject_id: UUID


class UnitInput(NamedInput):
    grade_subject_id: UUID


class TopicInput(NamedInput):
    unit_id: UUID


class EnrollmentInput(RecordInput):
    student_id: UUID
    section_id: UUID


class TeacherInput(RecordInput):
    teacher_id: UUID
    offering_id: UUID


Catalog = Literal[
    "periods", "levels", "grades", "sections", "subjects", "curricula", "offerings",
    "units", "topics", "enrollments", "teaching",
]
RECORDS = {
    "periods": (AcademicPeriod, PeriodInput), "levels": (EducationLevel, NamedInput),
    "grades": (Grade, GradeInput), "sections": (Section, SectionInput), "subjects": (Subject, NamedInput),
    "curricula": (GradeSubject, GradeSubjectInput), "offerings": (CourseOffering, OfferingInput),
    "units": (Unit, UnitInput), "topics": (Topic, TopicInput), "enrollments": (Enrollment, EnrollmentInput),
    "teaching": (TeachingAssignment, TeacherInput),
}

from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AcademicRecord:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    active: Mapped[bool] = mapped_column(default=True)


class AcademicPeriod(AcademicRecord, Base):
    __tablename__ = "academic_periods"
    __table_args__ = (CheckConstraint("ends_on >= starts_on", name="ck_period_dates"),)

    name: Mapped[str] = mapped_column(String(100), unique=True)
    starts_on: Mapped[date]
    ends_on: Mapped[date]


class EducationLevel(AcademicRecord, Base):
    __tablename__ = "education_levels"

    name: Mapped[str] = mapped_column(String(100), unique=True)


class Grade(AcademicRecord, Base):
    __tablename__ = "grades"
    __table_args__ = (
        UniqueConstraint("level_id", "ordinal"),
        CheckConstraint("ordinal > 0", name="ck_grade_ordinal"),
    )

    level_id: Mapped[UUID] = mapped_column(ForeignKey("education_levels.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    ordinal: Mapped[int]


class Section(AcademicRecord, Base):
    __tablename__ = "sections"
    __table_args__ = (
        UniqueConstraint("period_id", "grade_id", "name"),
        UniqueConstraint("id", "period_id"),
        UniqueConstraint("id", "grade_id"),
    )

    period_id: Mapped[UUID] = mapped_column(ForeignKey("academic_periods.id"), index=True)
    grade_id: Mapped[UUID] = mapped_column(ForeignKey("grades.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))


class Subject(AcademicRecord, Base):
    __tablename__ = "subjects"

    name: Mapped[str] = mapped_column(String(100), unique=True)


class GradeSubject(AcademicRecord, Base):
    __tablename__ = "grade_subjects"
    __table_args__ = (UniqueConstraint("grade_id", "subject_id"), UniqueConstraint("id", "grade_id"))

    grade_id: Mapped[UUID] = mapped_column(ForeignKey("grades.id"), index=True)
    subject_id: Mapped[UUID] = mapped_column(ForeignKey("subjects.id"), index=True)


class CourseOffering(AcademicRecord, Base):
    __tablename__ = "course_offerings"
    __table_args__ = (
        ForeignKeyConstraint(("section_id", "grade_id"), ("sections.id", "sections.grade_id")),
        ForeignKeyConstraint(("grade_subject_id", "grade_id"), ("grade_subjects.id", "grade_subjects.grade_id")),
        UniqueConstraint("section_id", "grade_subject_id"),
    )

    section_id: Mapped[UUID] = mapped_column(index=True)
    grade_subject_id: Mapped[UUID] = mapped_column(index=True)
    grade_id: Mapped[UUID]


class Unit(AcademicRecord, Base):
    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("grade_subject_id", "name"), UniqueConstraint("id", "grade_subject_id"))

    grade_subject_id: Mapped[UUID] = mapped_column(ForeignKey("grade_subjects.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))


class Topic(AcademicRecord, Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("unit_id", "name"), UniqueConstraint("id", "unit_id"))

    unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))


class Enrollment(AcademicRecord, Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        ForeignKeyConstraint(("section_id", "period_id"), ("sections.id", "sections.period_id")),
        UniqueConstraint("student_id", "section_id"),
        Index("uq_enrollment_active_period", "student_id", "period_id", unique=True, postgresql_where=text("active")),
    )

    student_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), index=True)
    section_id: Mapped[UUID] = mapped_column(index=True)
    period_id: Mapped[UUID] = mapped_column(index=True)


class TeachingAssignment(AcademicRecord, Base):
    __tablename__ = "teaching_assignments"
    __table_args__ = (UniqueConstraint("teacher_id", "offering_id"),)

    teacher_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), index=True)
    offering_id: Mapped[UUID] = mapped_column(ForeignKey("course_offerings.id"), index=True)

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, LargeBinary, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Reflection(Base):
    __tablename__ = "study_reflections"
    __table_args__ = (CheckConstraint("revision >= 0", name="ck_reflection_revision"),)

    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_sessions.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(default=0)
    payload: Mapped[bytes | None] = mapped_column(LargeBinary)
    shared: Mapped[bool] = mapped_column(default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LessonSummary(Base):
    __tablename__ = "learning_summaries"

    session_id: Mapped[UUID] = mapped_column(ForeignKey("study_reflections.session_id"), primary_key=True)
    facts: Mapped[dict] = mapped_column(JSONB)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConsultedMaterial(Base):
    __tablename__ = "learning_material_consultations"

    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_sessions.id"), primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("material_versions.id"), primary_key=True)
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GoalContinuity(Base):
    __tablename__ = "learning_goal_continuity"

    goal_id: Mapped[UUID] = mapped_column(ForeignKey("study_goals.id"), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_summaries.session_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SupportRequest(Base):
    __tablename__ = "learning_support_requests"
    __table_args__ = (CheckConstraint("status IN ('pending','in_review','addressed')", name="ck_learning_support_status"),)

    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_summaries.session_id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    handled_by: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeacherNote(Base):
    __tablename__ = "learning_teacher_notes"
    __table_args__ = (CheckConstraint("kind IN ('observation','recommendation','material','practice','follow_up')", name="ck_teacher_note_kind"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_sessions.id"), index=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    material_id: Mapped[UUID | None] = mapped_column(ForeignKey("material_versions.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TeacherNoteRevision(Base):
    __tablename__ = "learning_teacher_note_revisions"

    note_id: Mapped[UUID] = mapped_column(ForeignKey("learning_teacher_notes.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProtocolIncident(Base):
    __tablename__ = "learning_protocol_incidents"
    __table_args__ = (CheckConstraint("kind IN ('technical','interruption','exception')", name="ck_protocol_incident_kind"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_sessions.id"), index=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Intervention(Base):
    __tablename__ = "intervention_programs"
    __table_args__ = (CheckConstraint("status IN ('draft','ready','archived')", name="ck_intervention_status"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    section_id: Mapped[UUID] = mapped_column(ForeignKey("sections.id"), index=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    title: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(12), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProgramSlot(Base):
    __tablename__ = "intervention_slots"
    __table_args__ = (
        UniqueConstraint("program_id", "number", name="uq_intervention_slot_number"),
        CheckConstraint("number BETWEEN 1 AND 12 AND duration = 45", name="ck_intervention_slot_protocol"),
        CheckConstraint("status IN ('scheduled','held','cancelled')", name="ck_intervention_slot_status"),
        Index("ix_intervention_slot_course_date", "offering_id", "scheduled_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    program_id: Mapped[UUID] = mapped_column(ForeignKey("intervention_programs.id"))
    number: Mapped[int]
    offering_id: Mapped[UUID] = mapped_column(ForeignKey("course_offerings.id"))
    unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id"))
    topic_id: Mapped[UUID | None] = mapped_column(ForeignKey("topics.id"))
    teacher_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    version_id: Mapped[UUID] = mapped_column(ForeignKey("material_versions.id"))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration: Mapped[int] = mapped_column(default=45)
    status: Mapped[str] = mapped_column(String(12), default="scheduled")


class AttendanceReview(Base):
    __tablename__ = "intervention_attendance_reviews"
    __table_args__ = (
        CheckConstraint("status IN ('present','absent','interrupted','incomplete','technical','pending')", name="ck_attendance_status"),
        CheckConstraint("revision > 0", name="ck_attendance_revision"),
    )

    slot_id: Mapped[UUID] = mapped_column(ForeignKey("intervention_slots.id"), primary_key=True)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[UUID | None] = mapped_column(ForeignKey("learning_sessions.id"))
    teacher_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    status: Mapped[str] = mapped_column(String(16))
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

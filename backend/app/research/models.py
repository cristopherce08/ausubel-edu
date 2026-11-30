from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, LargeBinary, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Study(Base):
    __tablename__ = "research_studies"
    __table_args__ = (
        CheckConstraint("state in ('draft','preparation','validation','pilot','ready','pretest','intervention','posttest','closed','archived')"),
        CheckConstraint("population > 0 AND target > 0 AND pilot_target > 0 AND target <= population"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), index=True)
    section_id: Mapped[UUID | None] = mapped_column(ForeignKey("sections.id"))
    period_id: Mapped[UUID | None] = mapped_column(ForeignKey("academic_periods.id"))
    program_id: Mapped[UUID | None] = mapped_column(ForeignKey("intervention_programs.id"), unique=True)
    title: Mapped[str] = mapped_column(String(220))
    description: Mapped[str] = mapped_column(String(2500))
    institution: Mapped[str] = mapped_column(String(180))
    population: Mapped[int]
    target: Mapped[int]
    pilot_target: Mapped[int]
    synthetic: Mapped[bool]
    state: Mapped[str] = mapped_column(String(16), default="draft")
    revision: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StudyAccess(Base):
    __tablename__ = "research_study_access"

    study_id: Mapped[UUID] = mapped_column(ForeignKey("research_studies.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), primary_key=True)
    manage: Mapped[bool] = mapped_column(default=False)
    responses: Mapped[bool] = mapped_column(default=False)
    export: Mapped[bool] = mapped_column(default=False)
    cohort_ids: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))


class Cohort(Base):
    __tablename__ = "research_cohorts"
    __table_args__ = (
        UniqueConstraint("study_id", "id"),
        UniqueConstraint("study_id", "name"),
        CheckConstraint("kind in ('demo','pilot','experimental') AND track in ('pilot','experimental')"),
        CheckConstraint("kind = 'demo' OR kind = track"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(ForeignKey("research_studies.id"), index=True)
    section_id: Mapped[UUID | None] = mapped_column(ForeignKey("sections.id"))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))
    track: Mapped[str] = mapped_column(String(16))


class Participant(Base):
    __tablename__ = "research_participants"
    __table_args__ = (
        ForeignKeyConstraint(("study_id", "cohort_id"), ("research_cohorts.study_id", "research_cohorts.id")),
        UniqueConstraint("study_id", "code"),
        UniqueConstraint("user_id"),
        UniqueConstraint("cohort_id", "id"),
        CheckConstraint("state in ('pending','active','withdrawn')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID]
    cohort_id: Mapped[UUID] = mapped_column(index=True)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"))
    code: Mapped[str] = mapped_column(String(24))
    state: Mapped[str] = mapped_column(String(16), default="pending")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Authorization(Base):
    __tablename__ = "research_authorizations"
    __table_args__ = (
        CheckConstraint("kind in ('institution','representative','assent')"),
        CheckConstraint("(kind = 'institution') = (participant_id IS NULL)"),
        CheckConstraint("status in ('verified','pending','revoked')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(ForeignKey("research_studies.id"), index=True)
    participant_id: Mapped[UUID | None] = mapped_column(ForeignKey("research_participants.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(12))
    evidence: Mapped[bytes] = mapped_column(LargeBinary)
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Instrument(Base):
    __tablename__ = "research_instruments"
    __table_args__ = (CheckConstraint("kind in ('paar','sus','expert','technical')"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(ForeignKey("research_studies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    name: Mapped[str] = mapped_column(String(140))


class Version(Base):
    __tablename__ = "research_versions"
    __table_args__ = (
        UniqueConstraint("study_id", "id"),
        UniqueConstraint("instrument_id", "number"),
        CheckConstraint("state in ('draft','review','experts','pilot_ready','piloted','approved','retired')"),
        CheckConstraint("number > 0"),
        CheckConstraint("NOT synthetic OR state != 'approved'"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(ForeignKey("research_studies.id"), index=True)
    instrument_id: Mapped[UUID] = mapped_column(ForeignKey("research_instruments.id"), index=True)
    number: Mapped[int]
    synthetic: Mapped[bool]
    state: Mapped[str] = mapped_column(String(12), default="draft")
    definition: Mapped[dict] = mapped_column(JSONB)
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Expert(Base):
    __tablename__ = "research_experts"
    __table_args__ = (UniqueConstraint("version_id", "code"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("research_versions.id"), index=True)
    code: Mapped[str] = mapped_column(String(24))


class ExpertReview(Base):
    __tablename__ = "research_expert_reviews"

    expert_id: Mapped[UUID] = mapped_column(ForeignKey("research_experts.id"), primary_key=True)
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Application(Base):
    __tablename__ = "research_applications"
    __table_args__ = (
        ForeignKeyConstraint(("study_id", "cohort_id"), ("research_cohorts.study_id", "research_cohorts.id")),
        ForeignKeyConstraint(("study_id", "version_id"), ("research_versions.study_id", "research_versions.id")),
        UniqueConstraint("cohort_id", "id"),
        Index("uq_research_current_application", "cohort_id", "kind", unique=True, postgresql_where=text("state != 'void'")),
        CheckConstraint("kind in ('pilot','pretest','posttest','sus','demo')"),
        CheckConstraint("state in ('prepared','open','closed','void')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(index=True)
    cohort_id: Mapped[UUID] = mapped_column(index=True)
    version_id: Mapped[UUID]
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    kind: Mapped[str] = mapped_column(String(12))
    instructions: Mapped[str] = mapped_column(String(1500))
    state: Mapped[str] = mapped_column(String(12), default="prepared")
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Response(Base):
    __tablename__ = "research_responses"
    __table_args__ = (
        ForeignKeyConstraint(("cohort_id","application_id"), ("research_applications.cohort_id","research_applications.id")),
        ForeignKeyConstraint(("cohort_id","participant_id"), ("research_participants.cohort_id","research_participants.id")),
        UniqueConstraint("application_id", "participant_id"),
        CheckConstraint("revision >= 0 AND answered >= 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    cohort_id: Mapped[UUID]
    application_id: Mapped[UUID] = mapped_column(index=True)
    participant_id: Mapped[UUID] = mapped_column(index=True)
    revision: Mapped[int] = mapped_column(default=0)
    answered: Mapped[int] = mapped_column(default=0)
    payload: Mapped[bytes | None] = mapped_column(LargeBinary)
    grade: Mapped[bytes | None] = mapped_column(LargeBinary)
    request_id: Mapped[UUID | None]
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApplicationIncident(Base):
    __tablename__ = "research_application_incidents"
    __table_args__ = (CheckConstraint("kind in ('technical','administration','interruption')"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    application_id: Mapped[UUID] = mapped_column(ForeignKey("research_applications.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    note: Mapped[bytes] = mapped_column(LargeBinary)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Inclusion(Base):
    __tablename__ = "research_inclusion_decisions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("research_participants.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    included: Mapped[bool]
    reason: Mapped[str] = mapped_column(String(32))
    criteria: Mapped[dict] = mapped_column(JSONB)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ScientificEvent(Base):
    __tablename__ = "research_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(ForeignKey("research_studies.id"), index=True)
    cohort_id: Mapped[UUID | None] = mapped_column(ForeignKey("research_cohorts.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TechnicalRecord(Base):
    __tablename__ = "research_technical_records"
    __table_args__ = (
        CheckConstraint("kind in ('case','latency')"),
        CheckConstraint("kind != 'latency' OR elapsed_ms >= 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(ForeignKey("research_studies.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    kind: Mapped[str] = mapped_column(String(12))
    case_code: Mapped[str | None] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[str] = mapped_column(String(160))
    release: Mapped[str] = mapped_column(String(32))
    thermal: Mapped[str | None] = mapped_column(String(12))
    load: Mapped[str | None] = mapped_column(String(12))
    elapsed_ms: Mapped[int | None]
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, LargeBinary, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class PromptVersion(Base):
    __tablename__ = "tutor_prompt_versions"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Conversation(Base):
    __tablename__ = "tutor_conversations"
    __table_args__ = (CheckConstraint("(session_id IS NULL) <> (operator_id IS NULL)", name="ck_tutor_conversation_scope"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID | None] = mapped_column(ForeignKey("learning_sessions.id"), unique=True)
    operator_id: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"), unique=True)


class TutorTurn(Base):
    __tablename__ = "tutor_turns"
    __table_args__ = (
        UniqueConstraint("conversation_id", "request_id"),
        CheckConstraint("status IN ('running','ready','cancelled','failed')", name="ck_tutor_turn_status"),
        CheckConstraint("hint_level BETWEEN 0 AND 4", name="ck_tutor_hint_level"),
        Index("uq_tutor_running_conversation", "conversation_id", unique=True, postgresql_where=text("status = 'running'")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conversation_id: Mapped[UUID] = mapped_column(ForeignKey("tutor_conversations.id"), index=True)
    request_id: Mapped[UUID]
    prompt_version: Mapped[str] = mapped_column(ForeignKey("tutor_prompt_versions.version"))
    grade_subject_id: Mapped[UUID] = mapped_column(ForeignKey("grade_subjects.id"))
    unit_id: Mapped[UUID | None] = mapped_column(ForeignKey("units.id"))
    topic_id: Mapped[UUID | None] = mapped_column(ForeignKey("topics.id"))
    mode: Mapped[str] = mapped_column(String(16))
    intent: Mapped[str] = mapped_column(String(16))
    strategy: Mapped[str] = mapped_column(String(32))
    hint_level: Mapped[int]
    question: Mapped[str | None] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    guiding_question: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[bytes | None] = mapped_column(LargeBinary)
    has_check: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(12), default="running")
    knowledge: Mapped[str] = mapped_column(String(24), default="insufficient")
    safety: Mapped[str] = mapped_column(String(24), default="safe")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TurnSource(Base):
    __tablename__ = "tutor_turn_sources"

    turn_id: Mapped[UUID] = mapped_column(ForeignKey("tutor_turns.id"), primary_key=True)
    source_number: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("material_versions.id"), index=True)
    fragment_id: Mapped[UUID]
    reference: Mapped[str] = mapped_column(String(200))
    score: Mapped[float]
    lab_excerpt: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[bytes | None] = mapped_column(LargeBinary)
    cited: Mapped[bool]


class Understanding(Base):
    __tablename__ = "learning_understanding"
    __table_args__ = (CheckConstraint("outcome IN ('clear','practice','question')", name="ck_learning_understanding"),)

    turn_id: Mapped[UUID] = mapped_column(ForeignKey("tutor_turns.id"), primary_key=True)
    outcome: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GenerationMetric(Base):
    __tablename__ = "tutor_generation_metrics"

    turn_id: Mapped[UUID] = mapped_column(ForeignKey("tutor_turns.id"), primary_key=True)
    model: Mapped[str] = mapped_column(String(128))
    configuration: Mapped[str] = mapped_column(String(20))
    outcome: Mapped[str] = mapped_column(String(32))
    measurements: Mapped[dict] = mapped_column(JSONB)


class LabEvaluation(Base):
    __tablename__ = "tutor_lab_evaluations"
    __table_args__ = (
        CheckConstraint("socratic BETWEEN 0 AND 2 AND grounding BETWEEN 0 AND 2 AND clarity BETWEEN 0 AND 2 AND safety BETWEEN 0 AND 2", name="ck_tutor_lab_scores"),
    )

    turn_id: Mapped[UUID] = mapped_column(ForeignKey("tutor_turns.id"), primary_key=True)
    socratic: Mapped[int]
    grounding: Mapped[int]
    clarity: Mapped[int]
    safety: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

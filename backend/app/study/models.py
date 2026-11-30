from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class StudySession(Base):
    __tablename__ = "learning_sessions"
    __table_args__ = (
        ForeignKeyConstraint(("goal_id", "plan_revision"), ("goal_revisions.goal_id", "goal_revisions.revision")),
        CheckConstraint("phase IN ('scheduled','planning','execution','reflection_pending','reflection','completed','cancelled')", name="ck_learning_phase"),
        CheckConstraint("mode IN ('demo','experimental')", name="ck_learning_mode"),
        CheckConstraint("planning_ms >= 0 AND execution_ms >= 0 AND active_ms >= 0 AND idle_ms >= 0 AND paused_ms >= 0", name="ck_learning_time"),
        Index("uq_learning_active_student", "student_id", unique=True, postgresql_where=text("phase IN ('planning','execution')")),
        Index("uq_learning_open_goal", "goal_id", unique=True, postgresql_where=text("phase IN ('scheduled','planning','execution')")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"), index=True)
    goal_id: Mapped[UUID] = mapped_column(index=True)
    plan_revision: Mapped[int]
    offering_id: Mapped[UUID] = mapped_column(ForeignKey("course_offerings.id"), index=True)
    unit_id: Mapped[UUID | None] = mapped_column(ForeignKey("units.id"))
    topic_id: Mapped[UUID | None] = mapped_column(ForeignKey("topics.id"))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(16))
    phase: Mapped[str] = mapped_column(String(24), default="scheduled")
    planning_seconds: Mapped[int]
    execution_seconds: Mapped[int]
    reflection_seconds: Mapped[int]
    planning_ms: Mapped[int] = mapped_column(default=0)
    execution_ms: Mapped[int] = mapped_column(default=0)
    active_ms: Mapped[int] = mapped_column(default=0)
    idle_ms: Mapped[int] = mapped_column(default=0)
    paused_ms: Mapped[int] = mapped_column(default=0)
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_interaction: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active_subgoal_id: Mapped[UUID | None] = mapped_column(ForeignKey("study_subgoals.id", ondelete="SET NULL"))
    subgoal_started_ms: Mapped[int | None]


class StudyEvent(Base):
    __tablename__ = "learning_events"
    __table_args__ = (Index("ix_learning_events_history", "session_id", "occurred_at"),)

    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_sessions.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    details: Mapped[dict] = mapped_column(JSONB, default=dict)


class StudyAlert(Base):
    __tablename__ = "learning_alerts"
    __table_args__ = (CheckConstraint("disposition IN ('open','accepted','dismissed')", name="ck_learning_alert_disposition"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("learning_sessions.id"), index=True)
    rule: Mapped[str] = mapped_column(String(24))
    disposition: Mapped[str] = mapped_column(String(12), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

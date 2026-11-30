from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class StudyGoal(Base):
    __tablename__ = "study_goals"
    __table_args__ = (
        CheckConstraint("status IN ('pending','in_progress','completed','cancelled')", name="ck_goal_status"),
        CheckConstraint("duration_minutes BETWEEN 5 AND 240", name="ck_goal_duration"),
        Index("ix_goals_student_schedule", "student_id", "scheduled_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    student_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    offering_id: Mapped[UUID] = mapped_column(ForeignKey("course_offerings.id"), index=True)
    unit_id: Mapped[UUID | None] = mapped_column(ForeignKey("units.id"))
    topic_id: Mapped[UUID | None] = mapped_column(ForeignKey("topics.id"))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int]
    strategy: Mapped[str] = mapped_column(Text)
    resources: Mapped[str] = mapped_column(Text)
    criterion: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    revision: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    subgoals: Mapped[list["StudySubgoal"]] = relationship(
        order_by="StudySubgoal.position", cascade="all, delete-orphan", lazy="selectin"
    )


class StudySubgoal(Base):
    __tablename__ = "study_subgoals"
    __table_args__ = (
        UniqueConstraint("goal_id", "position", deferrable=True, initially="DEFERRED"),
        CheckConstraint("position >= 0", name="ck_subgoal_position"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    goal_id: Mapped[UUID] = mapped_column(ForeignKey("study_goals.id"), index=True)
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(160))
    done: Mapped[bool]


class GoalRevision(Base):
    __tablename__ = "goal_revisions"

    goal_id: Mapped[UUID] = mapped_column(ForeignKey("study_goals.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    snapshot: Mapped[dict] = mapped_column(JSONB)

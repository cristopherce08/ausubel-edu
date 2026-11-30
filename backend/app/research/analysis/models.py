from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class StatisticalRun(Base):
    __tablename__ = "research_statistical_runs"
    __table_args__ = (
        ForeignKeyConstraint(("study_id", "cohort_id"), ("research_cohorts.study_id", "research_cohorts.id")),
        CheckConstraint("profile IN ('demo','institutional')"),
        CheckConstraint("dataset_sha256 ~ '^[a-f0-9]{64}$'"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    study_id: Mapped[UUID] = mapped_column(index=True)
    cohort_id: Mapped[UUID] = mapped_column(index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    profile: Mapped[str] = mapped_column(String(16))
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    engine_sha256: Mapped[str] = mapped_column(String(64))
    engine_version: Mapped[str] = mapped_column(String(20))
    libraries: Mapped[dict] = mapped_column(JSONB)
    options: Mapped[dict] = mapped_column(JSONB)
    snapshot: Mapped[bytes] = mapped_column(LargeBinary)
    result: Mapped[bytes] = mapped_column(LargeBinary)
    engine_source: Mapped[bytes] = mapped_column(LargeBinary)
    report: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StatisticalReview(Base):
    __tablename__ = "research_statistical_reviews"
    __table_args__ = (CheckConstraint("status IN ('reviewed','changes_requested')"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_statistical_runs.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    status: Mapped[str] = mapped_column(String(18))
    evidence: Mapped[bytes] = mapped_column(LargeBinary)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

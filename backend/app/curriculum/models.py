from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (
        ForeignKeyConstraint(("unit_id", "grade_subject_id"), ("units.id", "units.grade_subject_id")),
        ForeignKeyConstraint(("topic_id", "unit_id"), ("topics.id", "topics.unit_id")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    grade_subject_id: Mapped[UUID] = mapped_column(index=True)
    unit_id: Mapped[UUID] = mapped_column(index=True)
    topic_id: Mapped[UUID | None] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    provenance: Mapped[str] = mapped_column(String(160))


class MaterialVersion(Base):
    __tablename__ = "material_versions"
    __table_args__ = (
        UniqueConstraint("material_id", "number"),
        CheckConstraint("number > 0 AND size_bytes > 0", name="ck_material_version_size"),
        CheckConstraint("approval IN ('draft','pending','approved','archived')", name="ck_material_approval"),
        CheckConstraint(
            "technical IN ('queued','running','extracted','indexed','error','removed')", name="ck_material_technical"
        ),
        CheckConstraint("operation IN ('extract','index','remove')", name="ck_material_operation"),
        Index("ix_material_queue", "technical", "available_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    material_id: Mapped[UUID] = mapped_column(ForeignKey("materials.id"), index=True)
    number: Mapped[int]
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("user_accounts.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("user_accounts.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    filename: Mapped[str] = mapped_column(String(200))
    suffix: Mapped[str] = mapped_column(String(8))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    approval: Mapped[str] = mapped_column(String(12), default="draft")
    technical: Mapped[str] = mapped_column(String(12), default="queued")
    operation: Mapped[str] = mapped_column(String(12), default="extract")
    job_token: Mapped[UUID] = mapped_column(default=uuid4)
    attempts: Mapped[int] = mapped_column(default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    error: Mapped[str | None] = mapped_column(String(64))
    paragraphs: Mapped[list[dict] | None] = mapped_column(JSONB)
    extraction_ms: Mapped[int | None]
    embedding_ms: Mapped[int | None]
    indexing_ms: Mapped[int | None]
    fragment_count: Mapped[int] = mapped_column(default=0)
    collection: Mapped[str | None] = mapped_column(String(80))
    model_state: Mapped[str | None] = mapped_column(String(12))


class Fragment(Base):
    __tablename__ = "material_fragments"
    __table_args__ = (UniqueConstraint("version_id", "position"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("material_versions.id"), index=True)
    position: Mapped[int]
    reference: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)


class RetrievalMetric(Base):
    __tablename__ = "retrieval_metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    grade_subject_id: Mapped[UUID] = mapped_column(ForeignKey("grade_subjects.id"))
    model_state: Mapped[str] = mapped_column(String(12))
    result_count: Mapped[int]
    embedding_ms: Mapped[int]
    retrieval_ms: Mapped[int]
    total_ms: Mapped[int]
    error: Mapped[str | None] = mapped_column(String(64))

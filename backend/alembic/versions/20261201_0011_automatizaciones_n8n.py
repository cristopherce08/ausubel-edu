"""Tablas de flujos y ejecuciones reales de automatización n8n.

Revision ID: 20261201_0011
Revises: 20261130_0010
"""
from datetime import UTC, datetime
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20261201_0011"
down_revision = "20261130_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "automation_workflows",
        sa.Column("code", sa.String(length=16), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("endpoint_path", sa.String(length=120), nullable=False),
        sa.Column("schedule_cron", sa.String(length=64), nullable=True),
        sa.Column("schedule_label", sa.String(length=96), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "automation_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workflow_code", sa.String(length=16), sa.ForeignKey("automation_workflows.code"), nullable=False),
        sa.Column("profile", sa.String(length=16), nullable=False),
        sa.Column("trigger_source", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("incident", sa.String(length=240), nullable=True),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("external_execution_id", sa.String(length=64), nullable=True),
        sa.Column("audit_event_id", sa.Integer(), sa.ForeignKey("audit_events.id", ondelete="SET NULL"), nullable=True),
        sa.CheckConstraint("profile = 'demo'", name="ck_automation_runs_demo_only"),
        sa.CheckConstraint("status IN ('running','success','warning','error','blocked')", name="ck_automation_runs_status"),
        sa.CheckConstraint(
            "trigger_source IN ('n8n_schedule','n8n_manual','admin_manual','test')",
            name="ck_automation_runs_trigger",
        ),
    )
    op.create_index("ix_automation_runs_workflow_code", "automation_runs", ["workflow_code"])
    op.create_index("ix_automation_runs_started_at", "automation_runs", ["started_at"])

    workflows_table = sa.table(
        "automation_workflows",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("endpoint_path", sa.String),
        sa.column("schedule_cron", sa.String),
        sa.column("schedule_label", sa.String),
        sa.column("enabled", sa.Boolean),
        sa.column("next_run_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        workflows_table,
        [
            {
                "code": "AUT-01",
                "name": "Precalentamiento programado de Ollama",
                "description": "Precalienta Qwen3 4B y BGE-M3 antes de las sesiones programadas usando la cola controlada de inferencia.",
                "endpoint_path": "/api/automation/aut-01/preheat",
                "schedule_cron": "0 7 * * 1-5",
                "schedule_label": "Lunes a viernes · 07:00 UTC",
                "enabled": True,
                "next_run_at": now,
            },
            {
                "code": "AUT-02",
                "name": "Monitoreo de disponibilidad de servicios",
                "description": "Verifica PostgreSQL, Qdrant, Ollama local, modelos instalados y cola documental registrando incidencias.",
                "endpoint_path": "/api/automation/aut-02/health-check",
                "schedule_cron": "*/5 * * * *",
                "schedule_label": "Cada 5 minutos",
                "enabled": True,
                "next_run_at": now,
            },
            {
                "code": "AUT-03",
                "name": "Reportes sintéticos autorizados",
                "description": "Genera resúmenes estadísticos verificables exclusivamente a partir de cohortes sintéticas cerradas sin PII.",
                "endpoint_path": "/api/automation/aut-03/synthetic-report",
                "schedule_cron": "0 18 * * 5",
                "schedule_label": "Viernes · 18:00 UTC",
                "enabled": True,
                "next_run_at": now,
            },
            {
                "code": "AUT-04",
                "name": "Notificaciones de materiales pendientes",
                "description": "Detecta versiones curriculares pendientes de aprobación docente o con fallo técnico sin exponer datos personales.",
                "endpoint_path": "/api/automation/aut-04/pending-materials",
                "schedule_cron": "0 */2 * * *",
                "schedule_label": "Cada 2 horas",
                "enabled": True,
                "next_run_at": now,
            },
            {
                "code": "AUT-05",
                "name": "Coordinación de respaldos protegidos",
                "description": "Valida precondiciones y crea instantáneas de Qdrant mediante interfaces autorizadas sin montar docker.sock.",
                "endpoint_path": "/api/automation/aut-05/backup-coordinate",
                "schedule_cron": "30 23 * * *",
                "schedule_label": "Diario · 23:30 UTC",
                "enabled": True,
                "next_run_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_automation_runs_started_at", table_name="automation_runs")
    op.drop_index("ix_automation_runs_workflow_code", table_name="automation_runs")
    op.drop_table("automation_runs")
    op.drop_table("automation_workflows")

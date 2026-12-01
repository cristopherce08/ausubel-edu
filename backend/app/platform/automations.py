"""Modelos, catálogo y utilidades puras para automatizaciones locales coordinadas con n8n."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import hmac
import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


AUTOMATION_ACTOR_ID = UUID("00000000-0000-4000-8000-00000000a001")

WORKFLOW_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "code": "AUT-01",
        "name": "Precalentamiento programado de Ollama",
        "description": "Precalienta Qwen3 4B y BGE-M3 antes de las sesiones programadas usando la cola controlada de inferencia.",
        "endpoint_path": "/api/automation/aut-01/preheat",
        "schedule_cron": "0 7 * * 1-5",
        "schedule_label": "Lunes a viernes · 07:00 UTC",
    },
    {
        "code": "AUT-02",
        "name": "Monitoreo de disponibilidad de servicios",
        "description": "Verifica PostgreSQL, Qdrant, Ollama local, modelos instalados y cola documental registrando incidencias.",
        "endpoint_path": "/api/automation/aut-02/health-check",
        "schedule_cron": "*/5 * * * *",
        "schedule_label": "Cada 5 minutos",
    },
    {
        "code": "AUT-03",
        "name": "Reportes sintéticos autorizados",
        "description": "Genera resúmenes estadísticos verificables exclusivamente a partir de cohortes sintéticas cerradas sin PII.",
        "endpoint_path": "/api/automation/aut-03/synthetic-report",
        "schedule_cron": "0 18 * * 5",
        "schedule_label": "Viernes · 18:00 UTC",
    },
    {
        "code": "AUT-04",
        "name": "Notificaciones de materiales pendientes",
        "description": "Detecta versiones curriculares pendientes de aprobación docente o con fallo técnico sin exponer datos personales.",
        "endpoint_path": "/api/automation/aut-04/pending-materials",
        "schedule_cron": "0 */2 * * *",
        "schedule_label": "Cada 2 horas",
    },
    {
        "code": "AUT-05",
        "name": "Coordinación de respaldos protegidos",
        "description": "Valida precondiciones y crea instantáneas de Qdrant mediante interfaces autorizadas sin montar docker.sock.",
        "endpoint_path": "/api/automation/aut-05/backup-coordinate",
        "schedule_cron": "30 23 * * *",
        "schedule_label": "Diario · 23:30 UTC",
    },
)

CATALOG_BY_CODE: dict[str, dict[str, Any]] = {item["code"]: item for item in WORKFLOW_CATALOG}


class AutomationWorkflow(Base):
    __tablename__ = "automation_workflows"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    endpoint_path: Mapped[str] = mapped_column(String(120))
    schedule_cron: Mapped[str | None] = mapped_column(String(64))
    schedule_label: Mapped[str] = mapped_column(String(96))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AutomationRun(Base):
    __tablename__ = "automation_runs"
    __table_args__ = (
        CheckConstraint("profile = 'demo'", name="ck_automation_runs_demo_only"),
        CheckConstraint(
            "status IN ('running','success','warning','error','blocked')",
            name="ck_automation_runs_status",
        ),
        CheckConstraint(
            "trigger_source IN ('n8n_schedule','n8n_manual','admin_manual','test')",
            name="ck_automation_runs_trigger",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workflow_code: Mapped[str] = mapped_column(ForeignKey("automation_workflows.code"), index=True)
    profile: Mapped[str] = mapped_column(String(16), default="demo")
    trigger_source: Mapped[str] = mapped_column(String(24), default="n8n_manual")
    status: Mapped[str] = mapped_column(String(16), default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None]
    incident: Mapped[str | None] = mapped_column(String(240))
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    external_execution_id: Mapped[str | None] = mapped_column(String(64))
    audit_event_id: Mapped[int | None] = mapped_column(ForeignKey("audit_events.id", ondelete="SET NULL"))


def redact_incident(message: str | None, limit: int = 240) -> str | None:
    """Normaliza mensajes de incidencia sin saltos de línea ni trazas sensibles."""
    if not message:
        return None
    clean = " ".join(str(message).split()).strip()
    return clean[:limit] if clean else None


def verify_automation_token(
    provided: str | None,
    configured: str | None,
    app_profile: str,
) -> tuple[bool, int, str | None]:
    """Valida en tiempo constante el token de automatización y restringe al perfil demo."""
    if app_profile != "demo":
        return False, 403, "Las automatizaciones están bloqueadas fuera del perfil de demostración."
    if not configured or not configured.strip():
        return False, 503, "AUTOMATION_TOKEN no está configurado en el backend de demostración."
    if not provided or not provided.strip():
        return False, 401, "Falta el token autorizado de automatización."
    if not hmac.compare_digest(provided.strip().encode("utf-8"), configured.strip().encode("utf-8")):
        return False, 401, "Token de automatización inválido."
    return True, 200, None


def compute_next_run_at(code: str, reference: datetime | None = None) -> datetime | None:
    """Calcula la próxima ejecución programada en UTC para cada flujo AUT-01..AUT-05."""
    now = (reference or datetime.now(UTC)).astimezone(UTC).replace(second=0, microsecond=0)
    if code == "AUT-01":
        candidate = now.replace(hour=7, minute=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)
        return candidate
    if code == "AUT-02":
        delta = 5 - (now.minute % 5)
        return now + timedelta(minutes=delta or 5)
    if code == "AUT-03":
        candidate = now.replace(hour=18, minute=0)
        days_ahead = (4 - candidate.weekday()) % 7
        candidate += timedelta(days=days_ahead)
        if candidate <= now:
            candidate += timedelta(days=7)
        return candidate
    if code == "AUT-04":
        next_hour = ((now.hour // 2) + 1) * 2
        if next_hour >= 24:
            return (now + timedelta(days=1)).replace(hour=0, minute=0)
        return now.replace(hour=next_hour, minute=0)
    if code == "AUT-05":
        candidate = now.replace(hour=23, minute=30)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate
    return None


def build_synthetic_digest(
    *,
    study_title: str,
    cohort_name: str,
    run_id: UUID,
    dataset_sha256: str,
    result: dict[str, Any],
    flow: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye un reporte agregado verificable estrictamente sin datos personales."""
    variables = result.get("variables") or {}
    paar = variables.get("paar") or {}
    paar_test = paar.get("test") or {}
    paar_change = paar.get("change") or {}
    paar_effect = paar_test.get("effect") or {}
    usage = result.get("usage") or {}
    technical = result.get("technical") or {}
    flow_data = flow or result.get("flow") or {}
    payload = {
        "synthetic_only": True,
        "non_scientific_disclaimer": "DEMOSTRACIÓN — DATOS SINTÉTICOS — NO CONSTITUYE EVIDENCIA CIENTÍFICA",
        "study_title": study_title,
        "cohort_name": cohort_name,
        "statistical_run_id": str(run_id),
        "dataset_sha256": dataset_sha256,
        "flow": {
            "registered": int(flow_data.get("registered", 0)),
            "included": int(flow_data.get("included", 0)),
            "complete_pairs": int(flow_data.get("complete_pairs", 0)),
        },
        "paar": {
            "n_pairs": paar_test.get("n"),
            "method": paar_test.get("method"),
            "mean_diff": paar_test.get("mean_diff"),
            "p_value": paar_test.get("p"),
            "p_holm": paar.get("p_holm"),
            "effect_name": paar_effect.get("name"),
            "effect_value": paar_effect.get("value"),
            "effect_magnitude": paar_effect.get("magnitude"),
            "change_percent": paar_change.get("percent"),
        },
        "usability_sus": {
            "mean": usage.get("mean"),
            "n": usage.get("n"),
            "criterion_met": usage.get("criterion_met"),
        },
        "technical": {
            "passed_local": technical.get("passed_local"),
            "planned": technical.get("planned"),
            "tcrf_local": technical.get("tcrf_local"),
        },
        "variables_count": len(variables),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload["report_sha256"] = sha256(encoded).hexdigest()
    return payload


def format_pending_materials_notification(
    pending_items: list[dict[str, Any]],
    failed_count: int,
) -> dict[str, Any]:
    """Resume materiales pendientes de aprobación o con fallo técnico sin exponer códigos de usuario."""
    sanitized = [
        {
            "material_id": str(item["material_id"]),
            "version_id": str(item["version_id"]),
            "title": str(item["title"]),
            "provenance": str(item["provenance"]),
            "version": int(item["version"]),
            "technical": str(item["technical"]),
            "uploaded_at": item["uploaded_at"].isoformat() if isinstance(item["uploaded_at"], datetime) else str(item["uploaded_at"]),
        }
        for item in pending_items
    ]
    count = len(sanitized)
    if count == 0 and failed_count == 0:
        headline = "Sin materiales pendientes de aprobación ni incidencias técnicas."
    elif count > 0 and failed_count > 0:
        headline = f"{count} material(es) pendiente(s) de aprobación y {failed_count} versión(es) con error técnico."
    elif count > 0:
        headline = f"{count} material(es) pendiente(s) de revisión docente."
    else:
        headline = f"{failed_count} versión(es) curricular(es) con error técnico requieren revisión."
    return {
        "pending_count": count,
        "technical_error_count": int(failed_count),
        "headline": headline,
        "items": sanitized[:25],
    }

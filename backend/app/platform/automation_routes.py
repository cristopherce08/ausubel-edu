"""Endpoints autenticados y acotados para flujos n8n (perfil demo) y panel administrativo."""
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.auth.dependencies import Config, Database, check_origin, require_permission
from app.auth.models import AuditEvent, UserAccount
from app.curriculum.models import Material, MaterialVersion
from app.platform.automations import (
    AUTOMATION_ACTOR_ID,
    CATALOG_BY_CODE,
    WORKFLOW_CATALOG,
    AutomationRun,
    AutomationWorkflow,
    build_synthetic_digest,
    compute_next_run_at,
    format_pending_materials_notification,
    redact_incident,
    verify_automation_token,
)
from app.platform.health import collect_services
from app.research.analysis.models import StatisticalRun
from app.research.analysis.preparation import canonical
from app.research.models import Cohort, Study
from app.study.private import reveal
from app.tutor.routes import inference_queue
from app.tutor.warmup import run_preheat


automation_router = APIRouter(prefix="/automation", tags=["Automatización n8n"])
admin_automation_router = APIRouter(prefix="/admin/automations", tags=["Panel de automatizaciones"])

VALID_TRIGGER_SOURCES = {"n8n_schedule", "n8n_manual", "admin_manual", "test"}


class TriggerPayload(BaseModel):
    trigger_source: Literal["n8n_schedule", "n8n_manual", "admin_manual", "test"] = "n8n_manual"
    execution_id: str | None = Field(default=None, max_length=64)


class IncidentPayload(BaseModel):
    workflow_code: Literal["AUT-01", "AUT-02", "AUT-03", "AUT-04", "AUT-05"]
    incident: str = Field(min_length=3, max_length=240)
    trigger_source: Literal["n8n_schedule", "n8n_manual", "admin_manual", "test"] = "n8n_manual"
    execution_id: str | None = Field(default=None, max_length=64)
    duration_ms: int = Field(default=0, ge=0, le=3_600_000)


class BackupConfirmPayload(BaseModel):
    coordination_id: UUID
    verified: bool
    archive_name: str = Field(min_length=5, max_length=160)
    archive_sha256: str = Field(min_length=64, max_length=64)
    error: str | None = Field(default=None, max_length=240)


def _extract_token(authorization: str | None, x_token: str | None) -> str | None:
    if x_token and x_token.strip():
        return x_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def _require_automation(
    request: Request,
    db: Database,
    settings: Config,
    authorization: str | None = Header(default=None),
    x_ausubel_automation_token: str | None = Header(default=None),
) -> None:
    provided = _extract_token(authorization, x_ausubel_automation_token)
    configured = settings.automation_token.get_secret_value() if settings.automation_token else None
    ok, status_code, detail = verify_automation_token(provided, configured, settings.app_profile)
    if not ok:
        event_name = "automation.institutional_blocked" if status_code == 403 else "automation.auth_denied"
        db.add(AuditEvent(event=event_name, actor_id=None))
        db.commit()
        raise HTTPException(status_code=status_code, detail=detail)
    _ = request


def _ensure_workflow_catalog(db: Database) -> dict[str, AutomationWorkflow]:
    rows = {row.code: row for row in db.scalars(select(AutomationWorkflow))}
    for spec in WORKFLOW_CATALOG:
        if spec["code"] not in rows:
            wf = AutomationWorkflow(
                code=spec["code"],
                name=spec["name"],
                description=spec["description"],
                endpoint_path=spec["endpoint_path"],
                schedule_cron=spec["schedule_cron"],
                schedule_label=spec["schedule_label"],
                enabled=True,
                next_run_at=compute_next_run_at(spec["code"]),
            )
            db.add(wf)
            rows[spec["code"]] = wf
    db.flush()
    return rows


def _serialize_run(row: AutomationRun) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "workflow_code": row.workflow_code,
        "profile": row.profile,
        "trigger_source": row.trigger_source,
        "status": row.status,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "duration_ms": row.duration_ms,
        "incident": row.incident,
        "summary": row.summary,
        "next_run_at": row.next_run_at.isoformat() if row.next_run_at else None,
        "external_execution_id": row.external_execution_id,
    }


def _record_run(
    db: Database,
    *,
    code: str,
    status: str,
    started_at: datetime,
    duration_ms: int,
    trigger_source: str,
    audit_event: str,
    actor_id: UUID | None,
    summary: dict[str, Any] | None = None,
    incident: str | None = None,
    execution_id: str | None = None,
) -> AutomationRun:
    catalog = _ensure_workflow_catalog(db)
    wf = catalog[code]
    now = datetime.now(UTC)
    next_run = compute_next_run_at(code, now)
    wf.next_run_at = next_run

    audit = AuditEvent(event=audit_event[:48], actor_id=actor_id)
    db.add(audit)
    db.flush()

    run = AutomationRun(
        id=uuid4(),
        workflow_code=code,
        profile="demo",
        trigger_source=trigger_source if trigger_source in VALID_TRIGGER_SOURCES else "n8n_manual",
        status=status,
        started_at=started_at,
        finished_at=now,
        duration_ms=max(0, int(duration_ms)),
        incident=redact_incident(incident),
        summary=summary,
        next_run_at=next_run,
        external_execution_id=(execution_id or "")[:64] or None,
        audit_event_id=audit.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


async def _exec_aut01(
    db: Database,
    settings: Config,
    *,
    trigger_source: str,
    execution_id: str | None,
    actor_id: UUID | None,
) -> tuple[int, dict[str, Any]]:
    started_at = datetime.now(UTC)
    t0 = perf_counter()
    try:
        runtime = await run_preheat(settings, inference_queue, actor_id or AUTOMATION_ACTOR_ID)
        duration_ms = round((perf_counter() - t0) * 1000)
        summary = {
            "ollama_available": runtime.get("ollama_available"),
            "chat_model": runtime.get("chat_model"),
            "embed_model": runtime.get("embed_model"),
            "chat_loaded": runtime.get("chat_loaded"),
            "embed_loaded": runtime.get("embed_loaded"),
            "preparation_state": runtime.get("preparation_state"),
            "elapsed_ms": runtime.get("elapsed_ms"),
        }
        status = "success" if runtime.get("chat_loaded") and runtime.get("embed_loaded") else "warning"
        incident = None if status == "success" else "Precalentamiento parcial de modelos en Ollama local."
        run = _record_run(
            db,
            code="AUT-01",
            status=status,
            started_at=started_at,
            duration_ms=duration_ms,
            trigger_source=trigger_source,
            audit_event="automation.aut01.ok" if status == "success" else "automation.aut01.warn",
            actor_id=actor_id,
            summary=summary,
            incident=incident,
            execution_id=execution_id,
        )
        return 200, _serialize_run(run)
    except HTTPException as exc:
        duration_ms = round((perf_counter() - t0) * 1000)
        status = "warning" if exc.status_code == 429 else "error"
        run = _record_run(
            db,
            code="AUT-01",
            status=status,
            started_at=started_at,
            duration_ms=duration_ms,
            trigger_source=trigger_source,
            audit_event="automation.aut01.busy" if exc.status_code == 429 else "automation.aut01.error",
            actor_id=actor_id,
            summary={"http_status": exc.status_code, "queue": inference_queue.snapshot()},
            incident=str(exc.detail),
            execution_id=execution_id,
        )
        return exc.status_code, _serialize_run(run)


async def _exec_aut02(
    db: Database,
    settings: Config,
    *,
    trigger_source: str,
    execution_id: str | None,
    actor_id: UUID | None,
) -> tuple[int, dict[str, Any]]:
    started_at = datetime.now(UTC)
    t0 = perf_counter()
    checks = await collect_services(settings)
    serialized_checks = {name: check.model_dump() for name, check in checks.items()}
    down = [name for name, check in checks.items() if not check.available]
    tech_errors = int(db.scalar(select(func.count(MaterialVersion.id)).where(MaterialVersion.technical == "error")) or 0)
    queued_jobs = int(
        db.scalar(
            select(func.count(MaterialVersion.id)).where(MaterialVersion.technical.in_(("queued", "running")))
        )
        or 0
    )
    queue_snap = inference_queue.snapshot()

    if down:
        status = "error"
        incident = f"Servicio(s) no disponible(s): {', '.join(down)}"
        audit_event = "automation.aut02.incident"
    elif tech_errors > 0:
        status = "warning"
        incident = f"{tech_errors} versión(es) de material curricular en error técnico."
        audit_event = "automation.aut02.warning"
    else:
        status = "success"
        incident = None
        audit_event = "automation.aut02.ok"

    duration_ms = round((perf_counter() - t0) * 1000)
    summary = {
        "services": serialized_checks,
        "down_services": down,
        "material_technical_errors": tech_errors,
        "material_jobs_active": queued_jobs,
        "tutor_queue": queue_snap,
    }
    run = _record_run(
        db,
        code="AUT-02",
        status=status,
        started_at=started_at,
        duration_ms=duration_ms,
        trigger_source=trigger_source,
        audit_event=audit_event,
        actor_id=actor_id,
        summary=summary,
        incident=incident,
        execution_id=execution_id,
    )
    return 200, _serialize_run(run)


def _exec_aut03(
    db: Database,
    settings: Config,
    *,
    trigger_source: str,
    execution_id: str | None,
    actor_id: UUID | None,
) -> tuple[int, dict[str, Any]]:
    started_at = datetime.now(UTC)
    t0 = perf_counter()
    row = db.execute(
        select(StatisticalRun, Study, Cohort)
        .join(Study, StatisticalRun.study_id == Study.id)
        .join(Cohort, StatisticalRun.cohort_id == Cohort.id)
        .where(
            StatisticalRun.profile == "demo",
            Study.synthetic.is_(True),
            Study.state.in_(("closed", "archived")),
            Cohort.kind == "demo",
            Cohort.track == "experimental",
        )
        .order_by(StatisticalRun.created_at.desc())
        .limit(1)
    ).first()

    if row is None:
        synthetic_studies = int(db.scalar(select(func.count(Study.id)).where(Study.synthetic.is_(True))) or 0)
        duration_ms = round((perf_counter() - t0) * 1000)
        run = _record_run(
            db,
            code="AUT-03",
            status="warning",
            started_at=started_at,
            duration_ms=duration_ms,
            trigger_source=trigger_source,
            audit_event="automation.aut03.skipped",
            actor_id=actor_id,
            summary={"synthetic_studies": synthetic_studies, "closed_statistical_runs": 0},
            incident="No hay corridas estadísticas sintéticas cerradas para generar reporte.",
            execution_id=execution_id,
        )
        return 200, _serialize_run(run)

    stat_run, study, cohort = row
    snapshot = reveal(settings, "analysis_snapshot", stat_run.id, stat_run.snapshot)
    result = reveal(settings, "analysis_result", stat_run.id, stat_run.result)
    capture = snapshot["data"]
    if sha256(canonical(capture)).hexdigest() != stat_run.dataset_sha256:
        duration_ms = round((perf_counter() - t0) * 1000)
        run = _record_run(
            db,
            code="AUT-03",
            status="error",
            started_at=started_at,
            duration_ms=duration_ms,
            trigger_source=trigger_source,
            audit_event="automation.aut03.error",
            actor_id=actor_id,
            summary={"statistical_run_id": str(stat_run.id)},
            incident="Falló la verificación SHA-256 de integridad de la cohorte sintética.",
            execution_id=execution_id,
        )
        return 503, _serialize_run(run)

    digest = build_synthetic_digest(
        study_title=study.title,
        cohort_name=cohort.name,
        run_id=stat_run.id,
        dataset_sha256=stat_run.dataset_sha256,
        result=result,
        flow=capture.get("flow"),
    )
    reports_dir = Path(settings.document_root) / "automation-reports"
    reports_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    report_file = reports_dir / f"aut03-synthetic-{stat_run.id.hex[:12]}.json"
    report_file.write_text(json.dumps(digest, indent=2, ensure_ascii=False), encoding="utf-8")
    digest["artifact_relative_path"] = f"automation-reports/{report_file.name}"

    duration_ms = round((perf_counter() - t0) * 1000)
    run = _record_run(
        db,
        code="AUT-03",
        status="success",
        started_at=started_at,
        duration_ms=duration_ms,
        trigger_source=trigger_source,
        audit_event="automation.aut03.ok",
        actor_id=actor_id,
        summary=digest,
        incident=None,
        execution_id=execution_id,
    )
    return 200, _serialize_run(run)


def _exec_aut04(
    db: Database,
    _settings: Config,
    *,
    trigger_source: str,
    execution_id: str | None,
    actor_id: UUID | None,
) -> tuple[int, dict[str, Any]]:
    started_at = datetime.now(UTC)
    t0 = perf_counter()
    pending_rows = db.execute(
        select(
            Material.id,
            MaterialVersion.id,
            Material.title,
            Material.provenance,
            MaterialVersion.number,
            MaterialVersion.technical,
            MaterialVersion.uploaded_at,
        )
        .join(MaterialVersion, Material.id == MaterialVersion.material_id)
        .where(MaterialVersion.approval == "pending")
        .order_by(MaterialVersion.uploaded_at.desc())
    ).all()
    failed_count = int(
        db.scalar(select(func.count(MaterialVersion.id)).where(MaterialVersion.technical == "error")) or 0
    )
    pending_items = [
        {
            "material_id": row[0],
            "version_id": row[1],
            "title": row[2],
            "provenance": row[3],
            "version": row[4],
            "technical": row[5],
            "uploaded_at": row[6],
        }
        for row in pending_rows
    ]
    summary = format_pending_materials_notification(pending_items, failed_count)
    status = "warning" if failed_count > 0 else "success"
    incident = f"{failed_count} versión(es) en error técnico de procesamiento." if failed_count > 0 else None
    duration_ms = round((perf_counter() - t0) * 1000)
    run = _record_run(
        db,
        code="AUT-04",
        status=status,
        started_at=started_at,
        duration_ms=duration_ms,
        trigger_source=trigger_source,
        audit_event="automation.aut04.ok",
        actor_id=actor_id,
        summary=summary,
        incident=incident,
        execution_id=execution_id,
    )
    return 200, _serialize_run(run)


async def _exec_aut05(
    db: Database,
    settings: Config,
    *,
    trigger_source: str,
    execution_id: str | None,
    actor_id: UUID | None,
) -> tuple[int, dict[str, Any]]:
    started_at = datetime.now(UTC)
    t0 = perf_counter()
    services = await collect_services(settings)
    active_jobs = int(
        db.scalar(
            select(func.count(MaterialVersion.id)).where(MaterialVersion.technical.in_(("queued", "running")))
        )
        or 0
    )
    coordination_id = uuid4()
    if not services["postgres"].available or not services["qdrant"].available:
        duration_ms = round((perf_counter() - t0) * 1000)
        run = _record_run(
            db,
            code="AUT-05",
            status="error",
            started_at=started_at,
            duration_ms=duration_ms,
            trigger_source=trigger_source,
            audit_event="automation.aut05.error",
            actor_id=actor_id,
            summary={"coordination_id": str(coordination_id), "postgres": services["postgres"].available, "qdrant": services["qdrant"].available},
            incident="PostgreSQL o Qdrant no están disponibles para coordinar respaldo.",
            execution_id=execution_id,
        )
        return 503, _serialize_run(run)

    snapshots: list[dict[str, Any]] = []
    qdrant_base = settings.qdrant_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=max(settings.service_timeout_seconds, 10.0), trust_env=False) as client:
            col_resp = await client.get(f"{qdrant_base}/collections")
            col_resp.raise_for_status()
            collections = [c["name"] for c in col_resp.json().get("result", {}).get("collections", [])]
            for name in collections:
                snap_resp = await client.post(f"{qdrant_base}/collections/{name}/snapshots")
                snap_resp.raise_for_status()
                snap_result = snap_resp.json().get("result") or {}
                snapshots.append({
                    "collection": name,
                    "snapshot_name": snap_result.get("name"),
                    "checksum": snap_result.get("checksum"),
                    "size": snap_result.get("size"),
                })
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        duration_ms = round((perf_counter() - t0) * 1000)
        run = _record_run(
            db,
            code="AUT-05",
            status="error",
            started_at=started_at,
            duration_ms=duration_ms,
            trigger_source=trigger_source,
            audit_event="automation.aut05.error",
            actor_id=actor_id,
            summary={"coordination_id": str(coordination_id), "error": type(exc).__name__},
            incident="No se pudo generar instantánea autorizada en Qdrant.",
            execution_id=execution_id,
        )
        return 503, _serialize_run(run)

    status = "warning" if active_jobs > 0 else "success"
    incident = f"Hay {active_jobs} trabajo(s) documental(es) activo(s); se recomienda revalidar antes del cifrado final." if active_jobs > 0 else None
    duration_ms = round((perf_counter() - t0) * 1000)
    summary = {
        "coordination_id": str(coordination_id),
        "profile": "demo",
        "postgres_ready": True,
        "qdrant_ready": True,
        "active_document_jobs": active_jobs,
        "qdrant_snapshots": snapshots,
        "host_backup_state": "awaiting_host_sync",
        "host_sync_command": "make automation-backup-sync",
        "docker_socket_mounted": False,
    }
    run = _record_run(
        db,
        code="AUT-05",
        status=status,
        started_at=started_at,
        duration_ms=duration_ms,
        trigger_source=trigger_source,
        audit_event="automation.aut05.requested",
        actor_id=actor_id,
        summary=summary,
        incident=incident,
        execution_id=execution_id,
    )
    return 200, _serialize_run(run)


async def _dispatch(
    code: str,
    db: Database,
    settings: Config,
    *,
    trigger_source: str,
    execution_id: str | None,
    actor_id: UUID | None,
) -> tuple[int, dict[str, Any]]:
    if code == "AUT-01":
        return await _exec_aut01(db, settings, trigger_source=trigger_source, execution_id=execution_id, actor_id=actor_id)
    if code == "AUT-02":
        return await _exec_aut02(db, settings, trigger_source=trigger_source, execution_id=execution_id, actor_id=actor_id)
    if code == "AUT-03":
        return _exec_aut03(db, settings, trigger_source=trigger_source, execution_id=execution_id, actor_id=actor_id)
    if code == "AUT-04":
        return _exec_aut04(db, settings, trigger_source=trigger_source, execution_id=execution_id, actor_id=actor_id)
    if code == "AUT-05":
        return await _exec_aut05(db, settings, trigger_source=trigger_source, execution_id=execution_id, actor_id=actor_id)
    raise HTTPException(404, "Flujo de automatización no reconocido")


@automation_router.get("/catalog", dependencies=[Depends(_require_automation)])
def automation_catalog(db: Database) -> dict[str, Any]:
    rows = _ensure_workflow_catalog(db)
    db.commit()
    return {
        "profile": "demo",
        "workflows": [
            {
                "code": row.code,
                "name": row.name,
                "description": row.description,
                "endpoint_path": row.endpoint_path,
                "schedule_cron": row.schedule_cron,
                "schedule_label": row.schedule_label,
                "enabled": row.enabled,
                "next_run_at": row.next_run_at.isoformat() if row.next_run_at else None,
            }
            for row in sorted(rows.values(), key=lambda item: item.code)
        ],
    }


@automation_router.post("/aut-01/preheat", dependencies=[Depends(_require_automation)])
async def aut_01_preheat(
    response: Response,
    db: Database,
    settings: Config,
    payload: TriggerPayload | None = None,
    x_n8n_execution_id: str | None = Header(default=None),
) -> dict[str, Any]:
    body = payload or TriggerPayload()
    code, result = await _exec_aut01(
        db, settings, trigger_source=body.trigger_source, execution_id=body.execution_id or x_n8n_execution_id, actor_id=None
    )
    if code >= 400:
        response.status_code = code
    return result


@automation_router.post("/aut-02/health-check", dependencies=[Depends(_require_automation)])
async def aut_02_health_check(
    db: Database,
    settings: Config,
    payload: TriggerPayload | None = None,
    x_n8n_execution_id: str | None = Header(default=None),
) -> dict[str, Any]:
    body = payload or TriggerPayload()
    _, result = await _exec_aut02(
        db, settings, trigger_source=body.trigger_source, execution_id=body.execution_id or x_n8n_execution_id, actor_id=None
    )
    return result


@automation_router.post("/aut-03/synthetic-report", dependencies=[Depends(_require_automation)])
def aut_03_synthetic_report(
    response: Response,
    db: Database,
    settings: Config,
    payload: TriggerPayload | None = None,
    x_n8n_execution_id: str | None = Header(default=None),
) -> dict[str, Any]:
    body = payload or TriggerPayload()
    code, result = _exec_aut03(
        db, settings, trigger_source=body.trigger_source, execution_id=body.execution_id or x_n8n_execution_id, actor_id=None
    )
    if code >= 400:
        response.status_code = code
    return result


@automation_router.post("/aut-04/pending-materials", dependencies=[Depends(_require_automation)])
def aut_04_pending_materials(
    db: Database,
    settings: Config,
    payload: TriggerPayload | None = None,
    x_n8n_execution_id: str | None = Header(default=None),
) -> dict[str, Any]:
    body = payload or TriggerPayload()
    _, result = _exec_aut04(
        db, settings, trigger_source=body.trigger_source, execution_id=body.execution_id or x_n8n_execution_id, actor_id=None
    )
    return result


@automation_router.post("/aut-05/backup-coordinate", dependencies=[Depends(_require_automation)])
async def aut_05_backup_coordinate(
    response: Response,
    db: Database,
    settings: Config,
    payload: TriggerPayload | None = None,
    x_n8n_execution_id: str | None = Header(default=None),
) -> dict[str, Any]:
    body = payload or TriggerPayload()
    code, result = await _exec_aut05(
        db, settings, trigger_source=body.trigger_source, execution_id=body.execution_id or x_n8n_execution_id, actor_id=None
    )
    if code >= 400:
        response.status_code = code
    return result


@automation_router.post("/aut-05/confirm", dependencies=[Depends(_require_automation)])
def aut_05_confirm(db: Database, payload: BackupConfirmPayload) -> dict[str, Any]:
    run = db.scalar(
        select(AutomationRun)
        .where(AutomationRun.workflow_code == "AUT-05")
        .order_by(AutomationRun.started_at.desc())
        .limit(1)
    )
    if run is None or (run.summary or {}).get("coordination_id") != str(payload.coordination_id):
        raise HTTPException(404, "Ticket de coordinación de respaldo no encontrado")
    updated = dict(run.summary or {})
    updated["host_backup_state"] = "verified" if payload.verified else "verification_failed"
    updated["archive_name"] = payload.archive_name
    updated["archive_sha256"] = payload.archive_sha256
    updated["verified_at"] = datetime.now(UTC).isoformat()
    run.summary = updated
    if not payload.verified:
        run.status = "error"
        run.incident = redact_incident(payload.error or "Falló la verificación en entorno aislado del respaldo")
    audit = AuditEvent(
        event="automation.aut05.synced" if payload.verified else "automation.aut05.sync_failed",
        actor_id=None,
    )
    db.add(audit)
    db.commit()
    db.refresh(run)
    return _serialize_run(run)


@automation_router.post("/incident", dependencies=[Depends(_require_automation)])
def report_incident(db: Database, payload: IncidentPayload) -> dict[str, Any]:
    started_at = datetime.now(UTC)
    run = _record_run(
        db,
        code=payload.workflow_code,
        status="error",
        started_at=started_at,
        duration_ms=payload.duration_ms,
        trigger_source=payload.trigger_source,
        audit_event=f"automation.{payload.workflow_code.lower().replace('-', '')}.n8n_err",
        actor_id=None,
        summary={"reported_by": "n8n_error_branch"},
        incident=payload.incident,
        execution_id=payload.execution_id,
    )
    return _serialize_run(run)


@admin_automation_router.get("", dependencies=[Depends(require_permission("services:read"))])
def admin_automation_overview(db: Database, settings: Config) -> dict[str, Any]:
    if settings.app_profile != "demo":
        return {
            "profile": settings.app_profile,
            "automation_enabled": False,
            "notice": "Las automatizaciones n8n están restringidas exclusivamente al perfil de demostración.",
            "workflows": [],
            "history": [],
            "incidents": [],
            "pending_notifications": None,
        }

    workflows = _ensure_workflow_catalog(db)
    db.commit()

    recent_runs = list(
        db.scalars(select(AutomationRun).order_by(AutomationRun.started_at.desc()).limit(60))
    )
    latest_by_code: dict[str, AutomationRun] = {}
    incidents_by_code: dict[str, int] = {code: 0 for code in CATALOG_BY_CODE}
    for run in recent_runs:
        latest_by_code.setdefault(run.workflow_code, run)
        if run.status in {"error", "warning", "blocked"} or run.incident:
            incidents_by_code[run.workflow_code] = incidents_by_code.get(run.workflow_code, 0) + 1

    workflow_views = []
    for code in sorted(workflows):
        wf = workflows[code]
        latest = latest_by_code.get(code)
        workflow_views.append({
            "code": wf.code,
            "name": wf.name,
            "description": wf.description,
            "endpoint_path": wf.endpoint_path,
            "schedule_cron": wf.schedule_cron,
            "schedule_label": wf.schedule_label,
            "enabled": wf.enabled,
            "next_run_at": (latest.next_run_at or wf.next_run_at).isoformat() if (latest and latest.next_run_at) or wf.next_run_at else None,
            "last_run": _serialize_run(latest) if latest else None,
            "recent_incidents_count": incidents_by_code.get(code, 0),
        })

    incidents = [
        _serialize_run(run)
        for run in recent_runs
        if run.status in {"error", "warning", "blocked"} or run.incident
    ][:15]

    latest_aut04 = latest_by_code.get("AUT-04")
    pending_notifications = latest_aut04.summary if latest_aut04 else None

    return {
        "profile": settings.app_profile,
        "automation_enabled": True,
        "notice": None,
        "workflows": workflow_views,
        "history": [_serialize_run(run) for run in recent_runs[:25]],
        "incidents": incidents,
        "pending_notifications": pending_notifications,
    }


ServicesAdmin = Annotated[UserAccount, Depends(require_permission("services:read"))]


@admin_automation_router.post(
    "/{code}/trigger",
    dependencies=[Depends(check_origin)],
)
async def admin_trigger_automation(
    code: str,
    response: Response,
    db: Database,
    settings: Config,
    actor: ServicesAdmin,
) -> dict[str, Any]:
    if settings.app_profile != "demo":
        db.add(AuditEvent(event="automation.institutional_blocked", actor_id=actor.id))
        db.commit()
        raise HTTPException(403, "Las automatizaciones están bloqueadas en el perfil institucional.")
    normalized = code.upper().strip()
    if normalized not in CATALOG_BY_CODE:
        raise HTTPException(404, "Flujo de automatización no reconocido")
    status_code, result = await _dispatch(
        normalized, db, settings, trigger_source="admin_manual", execution_id=None, actor_id=actor.id
    )
    if status_code >= 400:
        response.status_code = status_code
    return result

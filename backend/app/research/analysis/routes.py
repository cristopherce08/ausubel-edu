from base64 import b64decode, b64encode
from hashlib import sha256
from importlib.metadata import version as library_version
import platform
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Response
from sqlalchemy import select
from sqlalchemy.orm import load_only

from app.auth.dependencies import Config, Database
from app.research.access import Analyst, Exporter, access, event, fail, now, origin, scoped
from app.research.analysis import engine
from app.research.analysis.artifacts import build_package
from app.research.analysis.models import StatisticalReview, StatisticalRun
from app.research.analysis.preparation import canonical, digest, snapshot, verify_contributors
from app.research.analysis.report import make_pdf
from app.research.models import Cohort
from app.research.schema import Evidence, Input
from app.study.private import reveal, seal


router = APIRouter(prefix="/research/studies/{sid}/cohorts/{cid}/analysis", tags=["Laboratorio estadístico"])
DIRECTORY = Path(__file__).parent


class Options(Input):
    method: Literal["auto", "t", "wilcoxon"] = "auto"
    wilcoxon: Literal["auto", "asymptotic"] = "auto"
    continuity: bool = True
    holm: bool = True
    inclusion: Literal["eligible", "confirmed"] = "eligible"
    sensitivity: bool = False
    release: Evidence | None = None


class ReviewInput(Input):
    status: Literal["reviewed", "changes_requested"]
    reference: Evidence


class DownloadInput(Input):
    kind: Literal["pdf", "zip", "json"]
    purpose: Evidence


def scope(db, sid, cid, actor, capability, lock=False):
    study = access(db, sid, actor, capability, cohort_id=cid, lock=lock)
    cohort = scoped(db, Cohort, cid, sid)
    if not study.synthetic or cohort.kind != "demo" or cohort.track != "experimental":
        fail("El laboratorio solo admite cohortes experimentales de demostración", 403)
    return study, cohort


def run_for(db, sid, cid, rid, settings):
    row = db.get(StatisticalRun, rid)
    if row is None or (row.study_id, row.cohort_id, row.profile) != (sid, cid, settings.app_profile):
        fail("Ejecución no disponible", 404)
    return row


def base(row):
    return {"id": str(row.id), "study_id": str(row.study_id), "cohort_id": str(row.cohort_id),
            "profile": row.profile, "created_at": row.created_at.isoformat(), "dataset_sha256": row.dataset_sha256,
            "engine_sha256": row.engine_sha256, "engine_version": row.engine_version, "libraries": row.libraries,
            "options": row.options, "alpha": engine.ALPHA,
            "tolerance": {"relative": 1e-9, "absolute": 1e-10}}


def reviews(db, rid, settings=None):
    rows = db.scalars(select(StatisticalReview).where(StatisticalReview.run_id == rid)
                      .order_by(StatisticalReview.reviewed_at.desc(), StatisticalReview.id.desc()))
    return [{"status": item.status, "reviewed_at": item.reviewed_at.isoformat(),
             **(reveal(settings, "analysis_review", item.id, item.evidence) if settings else {})} for item in rows]


def private_snapshot(row, settings):
    return reveal(settings, "analysis_snapshot", row.id, row.snapshot)


@router.get("/preview")
def preview(sid: UUID, cid: UUID, db: Database, actor: Analyst, settings: Config):
    study, cohort = scope(db, sid, cid, actor, "responses")
    captured, _ = snapshot(db, study, cohort, actor, settings, Options().model_dump())
    return {"flow": captured["flow"], "criteria": captured["criteria"], "versions": captured["versions"],
            "releases": captured["technical"].get("releases", []),
            "selected_release": captured["technical"]["release"], "state": study.state,
            "exception_available": bool(captured["exception"])}


@router.get("/runs")
def list_runs(sid: UUID, cid: UUID, db: Database, actor: Analyst, settings: Config):
    scope(db, sid, cid, actor, "responses")
    rows = db.scalars(select(StatisticalRun).options(load_only(
        StatisticalRun.id, StatisticalRun.study_id, StatisticalRun.cohort_id, StatisticalRun.profile,
        StatisticalRun.created_at, StatisticalRun.dataset_sha256, StatisticalRun.engine_sha256,
        StatisticalRun.engine_version, StatisticalRun.libraries, StatisticalRun.options,
    )).where(StatisticalRun.study_id == sid, StatisticalRun.cohort_id == cid,
             StatisticalRun.profile == settings.app_profile)
      .order_by(StatisticalRun.created_at.desc(), StatisticalRun.id.desc()).limit(100))
    return [{**base(row), "review_state": next((item["status"] for item in reviews(db, row.id)), "pending")} for row in rows]


@router.post("/runs", status_code=201, dependencies=origin)
def create_run(sid: UUID, cid: UUID, data: Options, db: Database, actor: Analyst, settings: Config):
    study, cohort = scope(db, sid, cid, actor, "responses", lock=True)
    if study.state not in {"closed", "archived"}:
        fail("Cierra el estudio antes de congelar una ejecución")
    options = data.model_dump()
    captured, subjects = snapshot(db, study, cohort, actor, settings, options)
    if not captured["flow"]["registered"]:
        fail("Esta cohorte todavía no tiene registros que depurar")
    computed = engine.run(captured, options)
    source = Path(engine.__file__).read_bytes()
    row = StatisticalRun(
        id=uuid4(), study_id=sid, cohort_id=cid, actor_id=actor.id, profile=settings.app_profile,
        engine_version=engine.ENGINE, engine_sha256=sha256(source).hexdigest(), dataset_sha256=digest(captured),
        libraries={"python": platform.python_version(), **{name: library_version(name) for name in ("numpy", "scipy", "reportlab")}},
        options=options, created_at=now(),
    )
    frozen_report = make_pdf(captured, computed, base(row))
    row.snapshot = seal(settings, "analysis_snapshot", row.id, {"data": captured, "contributors": subjects})
    row.result = seal(settings, "analysis_result", row.id, computed)
    row.engine_source = seal(settings, "analysis_engine", row.id, {"source": source.decode()})
    row.report = seal(settings, "analysis_report", row.id, {"pdf": b64encode(frozen_report).decode(),
                                                           "dictionary": (DIRECTORY/"dictionary.md").read_text()})
    db.add(row)
    event(db, sid, actor, "analysis_run_created", cid, run_id=str(row.id), included=captured["flow"]["included"])
    db.commit()
    return {**base(row), "review_state": "pending", "result": computed, "versions": captured["versions"], "reviews": []}


@router.get("/runs/{rid}")
def detail(sid: UUID, cid: UUID, rid: UUID, db: Database, actor: Analyst, settings: Config):
    study, cohort = scope(db, sid, cid, actor, "responses")
    row = run_for(db, sid, cid, rid, settings)
    frozen = private_snapshot(row, settings)
    verify_contributors(db, study, cohort, frozen["contributors"])
    log = reviews(db, rid, settings)
    result = {**base(row), "result": reveal(settings, "analysis_result", rid, row.result), "versions": frozen["data"]["versions"],
              "reviews": log, "review_state": log[0]["status"] if log else "pending"}
    event(db, sid, actor, "analysis_run_read", cid, run_id=str(rid))
    db.commit()
    return result


@router.post("/runs/{rid}/review", status_code=201, dependencies=origin)
def record_review(sid: UUID, cid: UUID, rid: UUID, data: ReviewInput, db: Database, actor: Analyst, settings: Config):
    study, cohort = scope(db, sid, cid, actor, "responses", lock=True)
    row = run_for(db, sid, cid, rid, settings)
    verify_contributors(db, study, cohort, private_snapshot(row, settings)["contributors"])
    item = StatisticalReview(id=uuid4(), run_id=rid, actor_id=actor.id, status=data.status, reviewed_at=now())
    item.evidence = seal(settings, "analysis_review", item.id, {"reference": data.reference})
    db.add(item)
    event(db, sid, actor, "analysis_review_recorded", cid, run_id=str(rid), status=data.status)
    db.commit()
    return {"status": item.status, "reviewed_at": item.reviewed_at}


@router.post("/runs/{rid}/download", dependencies=origin, responses={
    200: {"content": {"application/pdf": {}, "application/zip": {}, "application/json": {}}, "description": "Artefacto reproducible"},
})
def download(sid: UUID, cid: UUID, rid: UUID, data: DownloadInput, db: Database, actor: Exporter, settings: Config):
    study, cohort = scope(db, sid, cid, actor, "export", lock=True)
    access(db, sid, actor, "responses", cohort_id=cid)
    row = run_for(db, sid, cid, rid, settings)
    frozen = private_snapshot(row, settings)
    verify_contributors(db, study, cohort, frozen["contributors"])
    capture = frozen["data"]
    payload = canonical(capture)
    if sha256(payload).hexdigest() != row.dataset_sha256:
        fail("La huella del conjunto analítico no coincide", 503)
    media = {"pdf": "application/pdf", "zip": "application/zip", "json": "application/json"}
    meta = {**base(row), "criteria": capture["criteria"], "versions": capture["versions"],
            "marca": "DEMOSTRACIÓN — DATOS SINTÉTICOS — NO CONSTITUYE EVIDENCIA CIENTÍFICA"}
    if data.kind == "json":
        result = reveal(settings, "analysis_result", rid, row.result)
        content = canonical({"manifest": meta, "results": result})
    else:
        artifact = reveal(settings, "analysis_report", rid, row.report)
        report = b64decode(artifact["pdf"], validate=True)
        if data.kind == "pdf":
            content = report
        else:
            result = reveal(settings, "analysis_result", rid, row.result)
            source = reveal(settings, "analysis_engine", rid, row.engine_source)["source"].encode()
            content = build_package(capture, payload, result, meta, source, report, artifact["dictionary"])
    event(db, sid, actor, "analysis_artifact_downloaded", cid, run_id=str(rid), kind=data.kind, purpose=data.purpose)
    db.commit()
    return Response(content, media_type=media[data.kind], headers={
        "Content-Disposition": f'attachment; filename="ausubel-demo-{rid.hex[:10]}.{data.kind}"', "Cache-Control": "no-store",
    })

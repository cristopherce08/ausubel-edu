from collections import Counter, defaultdict
import csv
from datetime import UTC, datetime
from io import StringIO
from statistics import mean
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import Response as FileResponse
from sqlalchemy import select

from app.auth.dependencies import Config, Database
from app.research.access import Analyst, Exporter, Manager, access, authorized, event, fail, origin, scoped
from app.research.applications import app_rows, calendar, completion, questionnaires, response_items, version_scoring
from app.research.catalog import expert_results, fields
from app.research.models import Application, Cohort, Inclusion, Participant, TechnicalRecord, Version
from app.research.schema import CaseInput, Evidence, InclusionInput, Input, LatencyInput
from app.research.scoring import DIMENSIONS, INDICATORS, RULE_VERSION
from app.study.completion_models import AttendanceReview


router = APIRouter(prefix="/research", tags=["Datos científicos"])
CONSTRUCTS = (*INDICATORS, *DIMENSIONS, "paar")
DATASETS = {
    "participants": ["participante_codigo", "estado"],
    "experts": ["instrumento_version", "version_huella", "reactivo", "criterio", "n", "v", "p"],
    "pilot": ["participante_codigo", "instrumento_version", "version_huella", "estado", "reactivo", "valor"],
    "pretest": ["participante_codigo", "instrumento_version", "version_huella", "estado", "reactivo", "valor"],
    "posttest": ["participante_codigo", "instrumento_version", "version_huella", "estado", "reactivo", "valor"],
    "sus": ["participante_codigo", "instrumento_version", "version_huella", "estado", "reactivo", "valor", "sus"],
    "indicators": ["participante_codigo", "aplicacion", "instrumento_version", "version_huella", "codigo", "directo", "porcentaje", "baremo"],
    "dimensions": ["participante_codigo", "aplicacion", "instrumento_version", "version_huella", "codigo", "directo", "porcentaje", "baremo"],
    "global": ["participante_codigo", "aplicacion", "instrumento_version", "version_huella", "codigo", "directo", "porcentaje", "baremo"],
    "attendance": ["participante_codigo", "sesion_numero", "estado", "revision", "verificada_en"],
    "technical": ["codigo", "hu", "estado", "evidencia", "release", "registrado_en"],
    "latencies": ["estado", "latencia_ms", "modelo_estado", "carga", "evidencia", "release", "registrado_en"],
    "pairs": ["participante_codigo", *[f"{name}_{phase}" for name in CONSTRUCTS for phase in ("pre", "post", "dif")],
              "version_huella", "asistencias", "elegible_analisis", "inclusion_decidida", "motivo_exclusion"],
}


def usable_people(db, study, cid):
    return [row for row in db.scalars(select(Participant).where(
        Participant.cohort_id == cid, Participant.state == "active").order_by(Participant.code))
            if authorized(db, study, row)]


def attendance_data(db, study):
    slots = calendar(db, study.program_id)
    slot_ids = {slot.id: slot.number for slot in slots}
    views = db.scalars(select(AttendanceReview).where(AttendanceReview.slot_id.in_(slot_ids)).order_by(
        AttendanceReview.revision.desc())).all()
    latest = {}
    for row in views:
        latest.setdefault((row.student_id, row.slot_id), row)
    by_student = defaultdict(dict)
    for (person, slot), item in latest.items():
        by_student[person][slot_ids[slot]] = item
    return slots, by_student


def matrix_rows(db, study, cohort):
    apps = {a.kind: a for a in questionnaires(db, study.id) if a.cohort_id == cohort.id and a.state != "void"}
    all_answers = {(row.participant_id, kind): row for kind, app in apps.items() for row in app_rows(db, app.id)}
    people = db.scalars(select(Participant).where(Participant.cohort_id == cohort.id).order_by(Participant.code)).all()
    decisions = db.scalars(select(Inclusion).where(Inclusion.participant_id.in_([p.id for p in people]))
                          .order_by(Inclusion.recorded_at.desc(), Inclusion.id.desc())).all()
    latest = {}
    for record in decisions:
        latest.setdefault(record.participant_id, record)
    sessions, attendance = attendance_data(db, study) if cohort.track == "experimental" else ([], {})
    for person in people:
        pre, post, usability = (all_answers.get((person.id, value)) for value in ("pretest", "posttest", "sus"))
        equivalent = "pretest" in apps and "posttest" in apps and apps["pretest"].version_id == apps["posttest"].version_id
        pair = bool(pre and post and pre.submitted_at and post.submitted_at and equivalent)
        actual = attendance.get(person.user_id, {})
        present = sum(row.status == "present" for row in actual.values())
        reason = ("withdrawn" if person.state == "withdrawn" else "authorization_pending" if not authorized(db, study, person)
                  else "version_mismatch" if pre and post and not equivalent else "missing_pair" if not pair
                  else "insufficient_attendance" if present < 10 else None)
        decision = latest.get(person.id)
        facts = {"participant_id": person.id, "code": person.code, "state": person.state, "pretest": completion(pre),
                 "posttest": completion(post), "sus": completion(usability), "attendance": present,
                 "intervention": "closed" if sessions and study.state in {"posttest", "closed", "archived"}
                 else "in_progress" if any(slot.status == "held" for slot in sessions) else "pending",
                 "paired_complete": pair, "eligible": reason is None, "reason": reason,
                 "decision": {"included": decision.included, "reason": decision.reason,
                              "recorded_at": decision.recorded_at, "criteria": decision.criteria} if decision else None}
        yield person, facts, pre, post, apps.get("pretest"), actual


@router.get("/studies/{sid}/cohorts/{cid}/matrix")
def matrix(sid: UUID, cid: UUID, db: Database, actor: Analyst):
    study = access(db, sid, actor, "responses", cohort_id=cid)
    cohort = scoped(db, Cohort, cid, sid)
    if cohort.track != "experimental":
        fail("La matriz de pares corresponde al seguimiento experimental", 422)
    result = [facts for _, facts, *_ in matrix_rows(db, study, cohort)]
    event(db, sid, actor, "matrix_read", cid)
    db.commit()
    return result


@router.post("/studies/{sid}/cohorts/{cid}/matrix/{pid}", status_code=201, dependencies=origin)
def decide(sid: UUID, cid: UUID, pid: UUID, data: InclusionInput, db: Database, actor: Analyst):
    study = access(db, sid, actor, "responses", lock=True, cohort_id=cid)
    cohort = scoped(db, Cohort, cid, sid)
    if cohort.track != "experimental" or study.state not in {"posttest", "closed"}:
        fail("Las decisiones de análisis se registran después de la intervención")
    for participant, facts, *_ in matrix_rows(db, study, cohort):
        if participant.id != pid:
            continue
        if data.included and (not facts["eligible"] or data.reason != "criteria_met"):
            fail("La inclusión requiere un par completo de la misma versión y al menos 10 asistencias")
        if not data.included and data.reason not in {facts["reason"], "methodological_review"}:
            fail("El motivo de exclusión debe corresponder a la evidencia")
        criteria = {key: facts[key] for key in ("paired_complete", "attendance", "eligible", "reason")}
        db.add(Inclusion(participant_id=pid, actor_id=actor.id, criteria=criteria, **data.model_dump()))
        event(db, sid, actor, "inclusion_recorded", cid, code=participant.code, included=data.included, reason=data.reason)
        db.commit()
        return {"saved": True}
    fail("Participante no disponible", 404)


def technical_rows(db, sid, kind):
    return db.scalars(select(TechnicalRecord).where(TechnicalRecord.study_id == sid, TechnicalRecord.kind == kind)
                      .order_by(TechnicalRecord.recorded_at.desc(), TechnicalRecord.id.desc())).all()


def case_row(row):
    return {"codigo": row.case_code, "hu": f"HU-{(int(row.case_code[-2:])-1)//3+1:02d}" if row.case_code else None,
            "estado": row.status, "evidencia": row.evidence, "release": row.release, "registrado_en": row.recorded_at}


def latency_row(row):
    return {"estado": row.status, "latencia_ms": row.elapsed_ms, "modelo_estado": row.thermal, "carga": row.load,
            "evidencia": row.evidence, "release": row.release, "registrado_en": row.recorded_at}


@router.post("/studies/{sid}/technical/cases", status_code=201, dependencies=origin)
def add_case(sid: UUID, data: CaseInput, db: Database, actor: Manager):
    access(db, sid, actor, lock=True)
    row = TechnicalRecord(study_id=sid, actor_id=actor.id, kind="case", case_code=data.code,
                          **data.model_dump(exclude={"code"}))
    db.add(row)
    event(db, sid, actor, "technical_case_recorded", code=data.code, status=data.status, release=data.release)
    db.commit()
    return case_row(row)


@router.post("/studies/{sid}/technical/latencies", status_code=201, dependencies=origin)
def add_latency(sid: UUID, data: LatencyInput, db: Database, actor: Manager):
    access(db, sid, actor, lock=True)
    row = TechnicalRecord(study_id=sid, actor_id=actor.id, kind="latency", **data.model_dump())
    db.add(row)
    event(db, sid, actor, "technical_latency_recorded", status=data.status, release=data.release)
    db.commit()
    return latency_row(row)


@router.get("/studies/{sid}/technical")
def technical(sid: UUID, db: Database, actor: Manager, release: str | None = None):
    study = access(db, sid, actor)
    cases = technical_rows(db, sid, "case")
    latencies = technical_rows(db, sid, "latency")
    chosen = release or (cases[0].release if cases else latencies[0].release if latencies else None)
    latest = {}
    for row in cases:
        if row.release == chosen:
            latest.setdefault(row.case_code, row)
    count = sum(row.status in {"passed", "institutional"} for row in latest.values())
    groups = defaultdict(list)
    for item in latencies:
        if item.release == chosen:
            groups[(item.thermal, item.load)].append(item)
    return {"release": chosen, "releases": sorted({row.release for row in [*cases, *latencies]}),
            "synthetic": study.synthetic, "validated": count, "planned": 18,
            "tcrf": round(100*count/18, 2) if latest else None,
            "cases": [case_row(row) for row in latest.values()],
            "latencies": [{"thermal": thermal, "load": load, "n": len(rows),
                           "counts": dict(Counter(row.status for row in rows)),
                           "mean_valid_ms": mean(valid) if (valid := [row.elapsed_ms for row in rows if row.status == "valid"]) else None}
                          for (thermal, load), rows in sorted(groups.items())]}


class ExportInput(Input):
    dataset: str
    purpose: Evidence
    version_id: UUID | None = None


def clean_csv(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip("\ufeff \t\r\n").startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def response_export(db, cohort, people, dataset, settings):
    lookup = {person.id: person.code for person in people}
    applications = db.scalars(select(Application).where(Application.cohort_id == cohort.id, Application.state == "closed")).all()
    for app in applications:
        if dataset in {"pilot", "pretest", "posttest", "sus"} and app.kind != dataset:
            continue
        version = db.get(Version, app.version_id)
        for row in app_rows(db, app.id):
            code = lookup.get(row.participant_id)
            if not code:
                continue
            common = {"participante_codigo": code, "instrumento_version": version.number, "version_huella": version.fingerprint}
            result = version_scoring(settings, row) if row.submitted_at else None
            if dataset in {"indicators", "dimensions", "global"}:
                if not result or "global" not in result:
                    continue
                group = {"paar": result["global"]} if dataset == "global" else result[dataset]
                for key, score in group.items():
                    yield {**common, "aplicacion": app.kind, "codigo": key, **score}
            else:
                values = response_items(row, settings)
                for number in range(1, len(version.definition["items"])+1):
                    yield {**common, "estado": completion(row), "reactivo": number, "valor": values.get(number),
                           "sus": result.get("sus") if result else None}


def direct_scores(data):
    return {key: value["directo"] for key, value in {
        **data["indicators"], **data["dimensions"], "paar": data["global"],
    }.items()}


def export_rows(db, study, cohort, data, settings):
    dataset = data.dataset
    if dataset in {"technical", "latencies"}:
        kind, render = ("case", case_row) if dataset == "technical" else ("latency", latency_row)
        return [render(row) for row in technical_rows(db, study.id, kind)]
    if dataset == "experts":
        version = scoped(db, Version, data.version_id, study.id)
        return [{"instrumento_version": version.number, "version_huella": version.fingerprint, "reactivo": row["item"],
                 "criterio": row["criterion"], "n": row["n"], "v": row["v"], "p": row["p"]}
                for row in expert_results(db, version, settings)["results"]]
    people = usable_people(db, study, cohort.id)
    if dataset == "participants":
        return [{"participante_codigo": person.code, "estado": person.state} for person in people]
    if dataset == "attendance":
        slots, by_student = attendance_data(db, study)
        return [{"participante_codigo": person.code, "sesion_numero": slot.number,
                 "estado": item.status if (item := by_student.get(person.user_id, {}).get(slot.number)) else "pending",
                 "revision": item.revision if item else None, "verificada_en": item.reviewed_at if item else None}
                for person in people for slot in slots]
    if dataset == "pairs":
        results = []
        allowed = {person.id for person in people}
        for person, facts, pre, post, app, _ in matrix_rows(db, study, cohort):
            if person.id not in allowed or not facts["paired_complete"]:
                continue
            pre_values = direct_scores(version_scoring(settings, pre))
            post_values = direct_scores(version_scoring(settings, post))
            row = {"participante_codigo": person.code, "version_huella": db.get(Version, app.version_id).fingerprint,
                   "asistencias": facts["attendance"], "elegible_analisis": facts["eligible"],
                   "motivo_exclusion": facts["decision"]["reason"] if facts["decision"] and not facts["decision"]["included"] else facts["reason"],
                   "inclusion_decidida": facts["decision"]["included"] if facts["decision"] else None}
            row.update({f"{key}_{phase}": value for key in CONSTRUCTS for phase, value in (
                ("pre", pre_values[key]), ("post", post_values[key]), ("dif", post_values[key]-pre_values[key]),
            )})
            results.append(row)
        return results
    return list(response_export(db, cohort, people, data.dataset, settings))


@router.post("/studies/{sid}/cohorts/{cid}/exports", dependencies=origin)
def export(sid: UUID, cid: UUID, data: ExportInput, db: Database, actor: Exporter, settings: Config):
    study = access(db, sid, actor, "export", lock=True, cohort_id=cid)
    cohort = scoped(db, Cohort, cid, sid)
    if not study.synthetic or cohort.kind != "demo":
        fail("La exportación de participantes reales permanece bloqueada", 403)
    if data.dataset not in DATASETS:
        fail("Conjunto de exportación desconocido", 422)
    if (data.dataset == "pilot" and cohort.track != "pilot") or (
        data.dataset in {"pretest", "posttest", "sus", "pairs", "attendance"} and cohort.track != "experimental"
    ):
        fail("El conjunto no corresponde a esta cohorte", 422)
    if data.dataset in {"experts", "technical", "latencies"}:
        access(db, sid, actor, "export")
    if data.dataset == "experts" and not data.version_id:
        fail("Selecciona la versión para el juicio de expertos", 422)
    if data.dataset in {"pairs", "attendance"} and study.state not in {"posttest", "closed", "archived"}:
        fail("Cierra la intervención antes de exportar este conjunto")
    output = StringIO(newline="")
    base = {
        "estudio_id": str(sid), "cohorte_id": str(cid), "cohorte_tipo": "demo", "cohorte_recorrido": cohort.track,
        "perfil": settings.app_profile, "marca": "DEMOSTRACIÓN", "exportado_en": datetime.now(UTC).isoformat(),
        "esquema_version": "1", "reglas_version": RULE_VERSION,
    }
    writer = csv.DictWriter(output, fieldnames=[*base, *DATASETS[data.dataset]], extrasaction="ignore")
    writer.writeheader()
    rows = export_rows(db, study, cohort, data, settings)
    for row in rows:
        writer.writerow({key: clean_csv(value) for key, value in {**base, **row}.items()})
    event(db, sid, actor, "dataset_exported", cid, dataset=data.dataset, purpose=data.purpose,
          rows=len(rows), version_id=str(data.version_id) if data.version_id else None)
    db.commit()
    filename = f"ausubel-demostracion-{settings.app_profile}-{sid.hex[:8]}-{cid.hex[:8]}-{data.dataset}.csv"
    return FileResponse(output.getvalue().encode("utf-8"), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})

"""Captura datos persistidos del mismo estudio y cohorte para un análisis."""
from collections import Counter
from hashlib import sha256
import json
from uuid import UUID

from sqlalchemy import select

from app.research.access import authorized, fail
from app.research.applications import app_rows, version_scoring
from app.research.models import Application, Participant, ScientificEvent, StudyAccess, Version
from app.research.reports import case_row, direct_scores, matrix_rows, technical_rows
from app.study.completion_models import ProgramSlot
from app.research.analysis.engine import VARIABLES


REASONS = ("withdrawn", "authorization_pending", "version_mismatch", "missing_pair", "insufficient_attendance",
           "methodological_review", "decision_pending")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def selected(primary_reasons, decision, policy):
    reasons = list(primary_reasons)
    if decision is not None and not decision["included"]:
        if decision["reason"] not in reasons:
            reasons.append(decision["reason"])
    if not reasons and decision is None and policy == "confirmed":
        reasons.append("decision_pending")
    return reasons


def score_if_valid(settings, row):
    if row is None or not row.submitted_at or not row.grade:
        return None
    result = version_scoring(settings, row)
    if not result or "global" not in result:
        return None
    scores = direct_scores(result)
    return (result["rule"], scores) if scores.keys() == VARIABLES.keys() else None


def freeze_technical(db, study, actor, selected_release):
    grant = db.get(StudyAccess, (study.id, actor.id))
    if grant.cohort_ids is not None:
        if selected_release:
            fail("La evidencia técnica requiere acceso a todo el estudio", 403)
        return {"release": None, "cases": [], "latencies": []}
    cases = technical_rows(db, study.id, "case")
    times = technical_rows(db, study.id, "latency")
    releases = sorted({row.release for row in [*cases, *times]})
    if selected_release is not None and selected_release not in releases:
        fail("Versión técnica no disponible", 422)
    release = selected_release if selected_release is not None else (cases or times)[0].release if cases or times else None
    latest = {}
    for row in cases:
        if row.release == release:
            latest.setdefault(row.case_code, row)
    return {"release": release, "releases": releases,
            "cases": [{**case_row(row), "registrado_en": row.recorded_at.isoformat()} for row in latest.values()],
            "latencies": [{"thermal": row.thermal, "load": row.load, "status": row.status, "elapsed_ms": row.elapsed_ms,
                           "evidence": row.evidence, "recorded_at": row.recorded_at.isoformat()}
                          for row in times if row.release == release]}


def snapshot(db, study, cohort, actor, settings, options):
    apps = {item.kind: item for item in db.scalars(select(Application).where(
        Application.study_id == study.id, Application.cohort_id == cohort.id, Application.state == "closed",
    )) if item.kind in {"pretest", "posttest", "sus"}}
    versions = {kind: db.get(Version, item.version_id) for kind, item in apps.items()}
    compatible = "pretest" in apps and "posttest" in apps and apps["pretest"].version_id == apps["posttest"].version_id
    cuts = {key: (9, 15) for key in ("nfme", "egot", "famm", "cvap", "naac", "reaf")}
    cuts["paar"] = (55, 88)
    if compatible:
        cuts.update(versions["pretest"].definition.get("dimension_cuts", {}))
    exception = db.scalar(select(ScientificEvent).where(
        ScientificEvent.study_id == study.id, ScientificEvent.action == "intervention_exception",
    ).order_by(ScientificEvent.occurred_at.desc(), ScientificEvent.id.desc()).limit(1))
    if options["sensitivity"] and exception is None:
        fail("La sensibilidad por asistencia requiere una excepción de calendario registrada")
    held = {slot.number for slot in db.scalars(select(ProgramSlot).where(
        ProgramSlot.program_id == study.program_id, ProgramSlot.status == "held",
    ))} if study.program_id else set()
    selection, pairs, subjects, sus = [], [], [], []
    overlaps, exclusions = Counter(), Counter()
    flow = dict.fromkeys(("registered", "authorized", "pre_complete", "post_complete", "complete_pairs",
                          "authorized_pairs", "attendance_sufficient", "eligible", "confirmed", "included", "excluded"), 0)
    usable = {}
    for i, (person, facts, pre, post, _, attendance) in enumerate(matrix_rows(db, study, cohort), 1):
        permitted = person.state == "active" and authorized(db, study, person)
        if permitted:
            subjects.append(str(person.id))
            usable[person.id] = person.code
        pre_complete = bool("pretest" in apps and pre and pre.submitted_at and pre.grade)
        post_complete = bool("posttest" in apps and post and post.submitted_at and post.grade)
        complete = pre_complete and post_complete and compatible
        verified = sum(number in held and entry.status == "present" for number, entry in attendance.items())
        reasons = []
        if not permitted:
            reasons.append("withdrawn" if person.state == "withdrawn" else "authorization_pending")
        if pre_complete and post_complete and not compatible:
            reasons.append("version_mismatch")
        if not pre_complete or not post_complete:
            reasons.append("missing_pair")
        if verified < 10:
            reasons.append("insufficient_attendance")
        decision = facts["decision"]
        eligible = not reasons
        final_reasons = selected(reasons, decision, options["inclusion"])
        included = not final_reasons
        overlaps.update(set(final_reasons))
        if not included:
            ordered = sorted(set(final_reasons), key=lambda key: REASONS.index(key) if key in REASONS else len(REASONS))
            exclusions[ordered[0]] += 1
        code = person.code if permitted else f"RESERVADO-{i:03}"
        before = score_if_valid(settings, pre) if permitted and pre_complete else None
        after = score_if_valid(settings, post) if permitted and post_complete and complete else None
        if complete and permitted:
            if not before or not after or before[0] != after[0] or before[0] != versions["pretest"].definition.get("rule"):
                fail("Las puntuaciones persistidas requieren revisión de integridad antes del análisis")
            pairs.append({"code": code, "pre": before[1], "post": after[1], "attendance": verified,
                          "included": included, "eligible": eligible,
                          "complementary": included or (reasons == ["insufficient_attendance"]
                              and (decision is None or decision["included"] or decision["reason"] == "insufficient_attendance")),
                          "instrument_sha256": versions["pretest"].fingerprint, "rule": before[0]})
        selection.append({"code": code, "authorized": permitted, "pre_complete": pre_complete, "post_complete": post_complete,
                          "complete_pair": complete, "attendance": verified, "eligible": eligible, "included": included,
                          "decision": decision["included"] if decision is not None else None,
                          "reasons": final_reasons, "primary_reason": next((key for key in REASONS if key in final_reasons), None),
                          "pre_paar": before[1]["paar"] if before is not None else None})
        counts = {"registered": 1, "authorized": permitted, "pre_complete": pre_complete, "post_complete": post_complete,
                  "complete_pairs": complete, "authorized_pairs": complete and permitted,
                  "attendance_sufficient": verified >= 10, "eligible": eligible,
                  "confirmed": eligible and decision is not None and decision["included"],
                  "included": included, "excluded": not included}
        for key, value in counts.items():
            flow[key] += int(value)
    if "sus" in apps:
        for row in app_rows(db, apps["sus"].id):
            if row.participant_id in usable:
                score = version_scoring(settings, row) if row.submitted_at else None
                sus.append({"code": usable[row.participant_id], "value": score["sus"] if score else None})
    usability = sorted(sus, key=lambda row: row["code"])
    return {"study": {"id": str(study.id), "title": study.title, "institution": study.institution, "target": study.target},
            "cohort": {"id": str(cohort.id), "name": cohort.name, "kind": cohort.kind, "track": cohort.track},
            "profile": settings.app_profile, "synthetic": True, "criteria": {"min_attendance": 10, "sessions": 12,
                "missing": "complete_pairs_only", "compatibility": "same_version_and_rule", "inclusion": options["inclusion"]},
            "flow": {**flow, "overlapping": dict(overlaps), "primary_exclusions": dict(exclusions)},
            "selection": selection, "pairs": pairs, "cuts": cuts, "sus": usability,
            "versions": {kind: {"id": str(version.id), "number": version.number, "sha256": version.fingerprint,
                                "rule": version.definition.get("rule")} for kind, version in versions.items()},
            "exception": exception.details if exception else None,
            "technical": freeze_technical(db, study, actor, options["release"])}, subjects


def verify_contributors(db, study, cohort, subjects):
    for key in subjects:
        person = db.get(Participant, UUID(key))
        if person is None or person.cohort_id != cohort.id or person.state != "active" or not authorized(db, study, person):
            fail("La ejecución contiene datos cuya autorización cambió. Genera otra ejecución.", 409)

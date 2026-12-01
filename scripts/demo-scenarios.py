#!/usr/bin/env python3
"""Crea o verifica escenarios sintéticos independientes A, B, C y D preservando intacta la semilla 20261130."""
import argparse
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
from random import Random
import secrets
import sys
from time import monotonic, sleep
from uuid import uuid4

import httpx


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://localhost:4280"
SEED_TITLE_MARKER = "DEMO-CFD6F2"

if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

from conftest import DemoCredentials  # noqa: E402
from research_fixtures import INSTRUCTIONS, PAAR_ITEMS, SUS_ITEMS, VERSION_NOTE  # noqa: E402
from synthetic_documents import ARGUMENTATION, COHESION, LINEAR_EQUATIONS, PHOTOSYNTHESIS, PROPORTIONALITY, WATER, docx  # noqa: E402


def load_demo_credentials() -> dict[str, DemoCredentials]:
    path = ROOT / ".local/demo-credentials.json"
    if not path.is_file():
        raise SystemExit("Falta .local/demo-credentials.json; ejecuta primero make configure-demo")
    rows = json.loads(path.read_text())
    return {item["role"]: DemoCredentials(code=item["code"], password=item["password"]) for item in rows}


def client() -> httpx.Client:
    return httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, trust_env=False, timeout=60)


def req(c: httpx.Client, method: str, path: str, expected: int | tuple[int, ...] = 200, **kwargs):
    res = c.request(method, f"/api/{path}", **kwargs)
    allowed = (expected,) if isinstance(expected, int) else expected
    if res.status_code not in allowed:
        raise RuntimeError(f"{method} /api/{path} devolvió {res.status_code}: {res.text[:250]}")
    return res


def login_with_retry(c: httpx.Client, creds: DemoCredentials) -> None:
    deadline = monotonic() + 140
    while True:
        res = c.post("/api/auth/login", json=creds)
        if res.status_code == 200:
            return
        if res.status_code == 429 and monotonic() < deadline:
            sleep(6)
            continue
        raise RuntimeError(f"Error de acceso para {creds['code']}: {res.status_code} {res.text[:160]}")


def vector_for_total(target_total: int, seed: int) -> list[int]:
    """Construye 24 respuestas enteras en [1,5] cuya suma exacta coincide con target_total."""
    assert 24 <= target_total <= 120
    vals = [target_total // 24] * 24
    rem = target_total - sum(vals)
    rng = Random(seed)
    indices = list(range(24))
    rng.shuffle(indices)
    for idx in indices[:rem]:
        vals[idx] += 1
    return vals


def ensure_indexed_material(admin: httpx.Client, teacher: httpx.Client, researcher: httpx.Client) -> dict:
    contexts = req(teacher, "GET", "academic/contexts").json()
    existing = next((c for c in contexts if c["subject"].startswith("DEMOSTRACIÓN · Sustentación") or c["subject"].startswith("Ciencia y Tecnología")), None)
    if existing and existing["units"] and existing["units"][0]["topics"]:
        ctx = existing
        unit_id = ctx["units"][0]["id"]
        topic_id = ctx["units"][0]["topics"][0]["id"]
    else:
        grades = req(admin, "GET", "academic/catalog/grades").json()
        grade_id = next(g["id"] for g in grades if g["values"]["ordinal"] == 4)
        subj = req(admin, "POST", "academic/catalog/subjects", 201, json={"name": f"Ciencia y Tecnología ESC-{uuid4().hex[:5].upper()}"}).json()
        ctx_row = req(admin, "POST", "academic/catalog/curricula", 201, json={"grade_id": grade_id, "subject_id": subj["id"]}).json()
        unit_id = req(admin, "POST", "academic/catalog/units", 201, json={"name": "Agua y ecosistemas", "grade_subject_id": ctx_row["id"]}).json()["id"]
        topic_id = req(admin, "POST", "academic/catalog/topics", 201, json={"name": "El ciclo del agua", "unit_id": unit_id}).json()["id"]
        ctx = {"id": ctx_row["id"], "grade_id": grade_id, "subject_id": subj["id"]}

    libs = req(teacher, "GET", "library/materials", params={"grade_subject_id": ctx["id"]}).json()
    for mat in libs:
        for v in mat.get("versions", []):
            if v["approval"] == "approved" and v["technical"] == "indexed":
                return {"context": ctx, "unit_id": unit_id, "topic_id": topic_id, "version_id": v["id"]}

    title = f"DEMOSTRACIÓN · Material sintético escenarios {uuid4().hex[:5].upper()}"
    content = docx(title, WATER)
    uploaded = req(
        teacher, "POST", "library/upload", 201,
        data={
            "grade_subject_id": ctx["id"],
            "unit_id": unit_id,
            "topic_id": topic_id,
            "title": title,
            "description": "DEMOSTRACIÓN — DATOS SINTÉTICOS",
            "provenance": "Equipo técnico local",
        },
        files={"file": ("escenarios.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    ).json()
    vid = uploaded["version_id"]
    deadline = monotonic() + 45
    while monotonic() < deadline:
        st = req(teacher, "GET", f"library/versions/{vid}").json()
        if st["technical"] == "extracted":
            break
        sleep(0.4)
    req(teacher, "POST", f"library/versions/{vid}/approve")
    deadline = monotonic() + 45
    while monotonic() < deadline:
        st = req(teacher, "GET", f"library/versions/{vid}").json()
        if st["technical"] == "indexed":
            break
        sleep(0.4)
    return {"context": ctx, "unit_id": unit_id, "topic_id": topic_id, "version_id": vid}


def submit_questionnaire(c: httpx.Client, app_id: str, values: list[int], *, submit: bool = True) -> None:
    q = req(c, "GET", f"research/questionnaires/{app_id}").json()
    body = {
        "version_id": q["version_id"],
        "revision": q["revision"],
        "request_id": str(uuid4()),
        "answers": [{"item_id": item["id"], "value": val} for item, val in zip(q["items"], values)],
    }
    if submit:
        req(c, "POST", f"research/questionnaires/{app_id}/submit", 200, json=body)
    else:
        req(c, "PUT", f"research/questionnaires/{app_id}", 200, json=body)


def create_scenario(
    code: str,
    title: str,
    desc: str,
    admin: httpx.Client,
    teacher: httpx.Client,
    researcher: httpx.Client,
    shared: dict,
    specs: list[dict],
    methods: tuple[str, ...],
) -> dict:
    mark = f"ESC-{code}-{uuid4().hex[:5].upper()}"
    accounts = {item["code"]: item for item in req(admin, "GET", "academic/accounts").json()}
    teacher_id = accounts["DEMO-DOC"]["id"]
    grade_id = next(g["id"] for g in req(admin, "GET", "academic/catalog/grades").json() if g["values"]["ordinal"] == 4)
    today = date.today()
    period_id = req(admin, "POST", "academic/catalog/periods", 201, json={
        "name": f"Periodo {mark}", "starts_on": (today - timedelta(days=90)).isoformat(), "ends_on": (today + timedelta(days=90)).isoformat(),
    }).json()["id"]
    exp_sec = req(admin, "POST", "academic/catalog/sections", 201, json={"name": f"Sec Exp {mark}", "period_id": period_id, "grade_id": grade_id}).json()["id"]
    pil_sec = req(admin, "POST", "academic/catalog/sections", 201, json={"name": f"Sec Pil {mark}", "period_id": period_id, "grade_id": grade_id}).json()["id"]
    offering_id = req(admin, "POST", "academic/catalog/offerings", 201, json={"section_id": exp_sec, "grade_subject_id": shared["context"]["id"]}).json()["id"]
    req(admin, "POST", "academic/catalog/teaching", 201, json={"teacher_id": teacher_id, "offering_id": offering_id})

    # Programa de 12 sesiones
    prog_id = req(researcher, "POST", "study/programs", 201, json={"title": f"DEMOSTRACIÓN · Prog {mark}", "section_id": exp_sec}).json()["id"]
    start = datetime.now(UTC).replace(hour=14, minute=0, second=0, microsecond=0) + timedelta(days=1)
    slots = [
        {
            "number": idx + 1, "offering_id": offering_id, "unit_id": shared["unit_id"], "topic_id": shared["topic_id"],
            "teacher_id": teacher_id, "version_id": shared["version_id"],
            "scheduled_at": (start + timedelta(days=(idx // 2) * 7 + (idx % 2) * 2)).isoformat(),
        }
        for idx in range(12)
    ]
    cal_slots = req(researcher, "PUT", f"study/programs/{prog_id}/calendar", json={"slots": slots}).json()["slots"]
    req(researcher, "PUT", f"study/programs/{prog_id}/state", json={"status": "ready"})

    study = req(researcher, "POST", "research/studies", 201, json={
        "title": title, "description": desc, "section_id": exp_sec, "period_id": period_id, "program_id": prog_id,
    }).json()
    sid = study["id"]
    root = f"research/studies/{sid}"
    req(researcher, "POST", f"{root}/authorization", 201, json={"status": "verified", "reference": f"FIC-INST-{mark}"})

    pil_cid = req(researcher, "POST", f"{root}/cohorts", 201, json={"name": f"DEMOSTRACIÓN Piloto {code}", "kind": "demo", "track": "pilot", "section_id": pil_sec}).json()["id"]
    exp_cid = req(researcher, "POST", f"{root}/cohorts", 201, json={"name": f"DEMOSTRACIÓN Exp {code}", "kind": "demo", "track": "experimental", "section_id": exp_sec}).json()["id"]

    # Instrumentos PAAR y SUS + 5 jueces ficticios
    paar_id = req(researcher, "POST", f"{root}/instruments", 201, json={"kind": "paar", "name": f"PAAR {code}"}).json()["id"]
    ver_body = {"items": PAAR_ITEMS, "instructions": VERSION_NOTE, "expert_scale": {"criteria": ["Pertinencia", "Claridad"], "minimum": 1, "maximum": 5}}
    v1 = req(researcher, "POST", f"{root}/instruments/{paar_id}/versions", 201, json=ver_body).json()
    v2 = req(researcher, "POST", f"{root}/instruments/{paar_id}/versions", 201, json={**ver_body, "items": ["Antes de estudiar, defino mi objetivo.", *PAAR_ITEMS[1:]]}).json()
    sus_id = req(researcher, "POST", f"{root}/instruments", 201, json={"kind": "sus", "name": f"SUS {code}"}).json()["id"]
    sus_v1 = req(researcher, "POST", f"{root}/instruments/{sus_id}/versions", 201, json={"items": SUS_ITEMS, "instructions": VERSION_NOTE, "expert_scale": {"criteria": ["Pertinencia"], "minimum": 1, "maximum": 5}}).json()

    req(researcher, "POST", f"{root}/state", json={"state": "preparation"})
    req(researcher, "POST", f"{root}/versions/{v1['id']}/state", json={"state": "review", "reference": "FIC-REV-1"})
    req(researcher, "POST", f"{root}/versions/{v2['id']}/state", json={"state": "review", "reference": "FIC-REV-2"})
    req(researcher, "POST", f"{root}/versions/{sus_v1['id']}/state", json={"state": "review", "reference": "FIC-REV-S"})
    req(researcher, "POST", f"{root}/state", json={"state": "validation"})
    req(researcher, "POST", f"{root}/versions/{v1['id']}/state", json={"state": "experts", "reference": "FIC-EXP-0"})
    for j in range(5):
        judge = req(researcher, "POST", f"{root}/versions/{v1['id']}/experts", 201, json={"code": f"FIC-J{j+1}"}).json()
        req(researcher, "PUT", f"{root}/versions/{v1['id']}/experts/{judge['id']}", json={
            "ratings": {"Pertinencia": [5] * 24, "Claridad": [4 if j % 2 else 5] * 24},
            "observations": "DEMOSTRACIÓN — DATOS SINTÉTICOS.",
        })
    req(researcher, "POST", f"{root}/versions/{v1['id']}/state", json={"state": "pilot_ready", "reference": "FIC-PIL-0"})
    req(researcher, "POST", f"{root}/state", json={"state": "pilot"})

    # 3 estudiantes piloto con varianza consistente (alpha > 0.90)
    pil_people = []
    pil_clients = []
    for i, total in enumerate((48, 72, 96)):
        pw = secrets.token_urlsafe(20)
        acc = req(admin, "POST", "academic/accounts", 201, json={"role": "student", "password": pw}).json()
        req(admin, "POST", "academic/catalog/enrollments", 201, json={"student_id": acc["id"], "section_id": pil_sec})
        p = req(researcher, "POST", f"{root}/cohorts/{pil_cid}/participants", 201, json={"user_id": acc["id"]}).json()
        for k in ("representative", "assent"):
            req(researcher, "POST", f"{root}/cohorts/{pil_cid}/participants/{p['id']}/authorizations/{k}", 201, json={"status": "verified", "reference": f"FIC-P-{i}"})
        req(researcher, "POST", f"{root}/cohorts/{pil_cid}/participants/{p['id']}/state", json={"state": "active", "reason": "verified"})
        c = client()
        login_with_retry(c, DemoCredentials(code=acc["code"], password=pw))
        pil_people.append(p)
        pil_clients.append((c, total))

    pil_app = req(researcher, "POST", f"{root}/cohorts/{pil_cid}/applications", 201, json={
        "kind": "pilot", "version_id": v1["id"], "instructions": INSTRUCTIONS, "participant_ids": [p["id"] for p in pil_people],
    }).json()
    req(researcher, "POST", f"{root}/cohorts/{pil_cid}/applications/{pil_app['id']}/state", json={"state": "open", "reference": "FIC-PIL-OPEN"})
    for idx, (c, total) in enumerate(pil_clients):
        submit_questionnaire(c, pil_app["id"], vector_for_total(total, 1000 + idx))
        c.close()
    req(researcher, "POST", f"{root}/cohorts/{pil_cid}/applications/{pil_app['id']}/state", json={"state": "closed", "reference": "FIC-PIL-CLOSE"})
    req(researcher, "POST", f"{root}/versions/{v1['id']}/state", json={"state": "piloted", "reference": "FIC-PIL-OK"})
    req(researcher, "POST", f"{root}/state", json={"state": "ready"})

    # Crear estudiantes experimentales de este escenario antes de iniciar pretest
    exp_records = []
    for idx, spec in enumerate(specs):
        pw = secrets.token_urlsafe(20)
        acc = req(admin, "POST", "academic/accounts", 201, json={"role": "student", "password": pw}).json()
        req(admin, "POST", "academic/catalog/enrollments", 201, json={"student_id": acc["id"], "section_id": exp_sec})
        p = req(researcher, "POST", f"{root}/cohorts/{exp_cid}/participants", 201, json={"user_id": acc["id"]}).json()
        for k in ("representative", "assent"):
            req(researcher, "POST", f"{root}/cohorts/{exp_cid}/participants/{p['id']}/authorizations/{k}", 201, json={"status": "verified", "reference": f"FIC-E-{code}-{idx}"})
        req(researcher, "POST", f"{root}/cohorts/{exp_cid}/participants/{p['id']}/state", json={"state": "active", "reason": "verified"})
        c = client()
        login_with_retry(c, DemoCredentials(code=acc["code"], password=pw))
        exp_records.append({"acc": acc, "person": p, "client": c, "spec": spec})

    req(researcher, "POST", f"{root}/state", json={"state": "pretest"})

    # Pretest
    pre_targets = [r for r in exp_records if r["spec"].get("pre") is not None]
    pre_app = req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications", 201, json={
        "kind": "pretest", "version_id": v1["id"], "instructions": INSTRUCTIONS, "participant_ids": [r["person"]["id"] for r in pre_targets],
    }).json()
    req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications/{pre_app['id']}/state", json={"state": "open", "reference": "FIC-PRE-OPEN"})
    for idx, r in enumerate(pre_targets):
        submit_questionnaire(r["client"], pre_app["id"], vector_for_total(r["spec"]["pre"], 2000 + idx), submit=True)
    req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications/{pre_app['id']}/state", json={"state": "closed", "reference": "FIC-PRE-CLOSE"})

    # Intervención y asistencias
    req(researcher, "POST", f"{root}/state", json={"state": "intervention"})
    for s_idx, slot in enumerate(cal_slots):
        req(researcher, "PUT", f"study/programs/{prog_id}/slots/{s_idx + 1}/state", json={"status": "held"})
        for r in exp_records:
            present_count = r["spec"].get("attendance", 12)
            if s_idx < present_count:
                req(teacher, "PUT", f"study/teacher/slots/{slot['id']}/attendance/{r['acc']['id']}", json={
                    "revision": 0, "status": "present", "text": "DEMOSTRACIÓN — asistencia sintética verificada.",
                })

    # Postest (y simulaciones de exclusión si el escenario lo indica)
    req(researcher, "POST", f"{root}/state", json={"state": "posttest"})

    # Verificar que la API rechaza mezcla de versiones v2 frente a v1 en postest
    incompatible_code = req(
        researcher, "POST", f"{root}/cohorts/{exp_cid}/applications", (409, 422),
        json={"kind": "posttest", "version_id": v2["id"], "instructions": INSTRUCTIONS, "participant_ids": [exp_records[0]["person"]["id"]]},
    ).status_code

    post_targets = [r for r in exp_records if r["spec"].get("assign_post", True)]
    post_app = req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications", 201, json={
        "kind": "posttest", "version_id": v1["id"], "instructions": INSTRUCTIONS, "participant_ids": [r["person"]["id"] for r in post_targets],
    }).json()
    req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications/{post_app['id']}/state", json={"state": "open", "reference": "FIC-POST-OPEN"})
    for idx, r in enumerate(post_targets):
        if r["spec"].get("post") is not None:
            submit_questionnaire(r["client"], post_app["id"], vector_for_total(r["spec"]["post"], 3000 + idx), submit=bool(r["spec"].get("submit_post", True)))
    req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications/{post_app['id']}/state", json={"state": "closed", "reference": "FIC-POST-CLOSE"})

    # Estados posteriores para escenario B (retirado / autorización pendiente)
    for r in exp_records:
        if r["spec"].get("withdraw"):
            req(researcher, "POST", f"{root}/cohorts/{exp_cid}/participants/{r['person']['id']}/state", json={"state": "withdrawn", "reason": "participant_request"})
        if r["spec"].get("revoke_assent"):
            req(researcher, "POST", f"{root}/cohorts/{exp_cid}/participants/{r['person']['id']}/authorizations/assent", 201, json={"status": "pending", "reference": "FIC-REVOC"})

    # Aplicar SUS antes de cerrar el estudio (requerido por el flujo científico)
    sus_targets = [r for r in exp_records if not r["spec"].get("withdraw") and not r["spec"].get("revoke_assent")]
    sus_app = req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications", 201, json={
        "kind": "sus", "version_id": sus_v1["id"], "instructions": INSTRUCTIONS, "participant_ids": [r["person"]["id"] for r in sus_targets],
    }).json()
    req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications/{sus_app['id']}/state", json={"state": "open", "reference": "FIC-SUS-OPEN"})
    for r in sus_targets:
        submit_questionnaire(r["client"], sus_app["id"], [4, 2, 4, 2, 4, 2, 4, 2, 4, 2], submit=True)
    req(researcher, "POST", f"{root}/cohorts/{exp_cid}/applications/{sus_app['id']}/state", json={"state": "closed", "reference": "FIC-SUS-CLOSE"})

    for r in exp_records:
        r["client"].close()

    req(researcher, "POST", f"{root}/state", json={"state": "closed"})

    # Corridas del laboratorio estadístico
    runs = []
    for method in methods:
        run_res = req(researcher, "POST", f"{root}/cohorts/{exp_cid}/analysis/runs", 201, json={"method": method, "inclusion": "eligible"}).json()
        paar_res = run_res["result"]["variables"]["paar"]
        runs.append({
            "run_id": run_res["id"],
            "method": method,
            "flow": run_res["result"]["flow"],
            "test": paar_res["test"],
            "assumptions": paar_res["assumptions"],
            "signs": paar_res["signs"],
            "change": paar_res["change"],
            "decision": paar_res["decision"],
            "warnings": paar_res["warnings"],
        })

    return {
        "scenario": code,
        "title": title,
        "study_id": sid,
        "cohort_id": exp_cid,
        "incompatible_post_version_status": incompatible_code,
        "runs": runs,
    }


def scenario_specs() -> dict[str, tuple[str, str, list[dict], tuple[str, ...]]]:
    rng = Random(20261201)
    spec_a = [
        {"pre": 58 + (i % 15) + rng.randint(-2, 2), "post": 78 + (i % 15) + rng.randint(-2, 3), "attendance": 10 + (i % 3)}
        for i in range(30)
    ]
    spec_b = [
        {"pre": 60, "post": 80, "attendance": 12},
        {"pre": 64, "post": 84, "attendance": 11},
        {"pre": 68, "post": 86, "attendance": 10},
        {"pre": 72, "post": 90, "attendance": 12},
        {"pre": 62, "post": 75, "attendance": 12, "withdraw": True},
        {"pre": 65, "post": 70, "attendance": 11, "withdraw": True},
        {"pre": 59, "post": 77, "attendance": 11, "revoke_assent": True},
        {"pre": 61, "post": 79, "attendance": 10, "revoke_assent": True},
        {"pre": 63, "post": 81, "attendance": 5},
        {"pre": 67, "post": 82, "attendance": 7},
        {"pre": 66, "post": 80, "attendance": 12, "submit_post": False},
        {"pre": 70, "post": None, "attendance": 11, "assign_post": False},
    ]
    deltas_c = [12, 8, 10, 6, 15, 4, 8, 14, -4, -6, -8, 0, 0, 0]
    spec_c = [{"pre": 62 + (i % 7) * 2, "post": 62 + (i % 7) * 2 + deltas_c[i], "attendance": 11} for i in range(len(deltas_c))]
    spec_d = [{"pre": 70, "post": 70, "attendance": 12}, {"pre": 72, "post": 72, "attendance": 12}, {"pre": 74, "post": 74, "attendance": 12}]

    return {
        "A": ("DEMOSTRACIÓN · Escenario A — 30 pares elegibles", "DEMOSTRACIÓN — DATOS SINTÉTICOS. Muestra completa elegible n=30.", spec_a, ("auto",)),
        "B": ("DEMOSTRACIÓN · Escenario B — Exclusión y trazabilidad", "DEMOSTRACIÓN — DATOS SINTÉTICOS. Retiros, autorizaciones pendientes, asistencia insuficiente e incompletos.", spec_b, ("auto",)),
        "C": ("DEMOSTRACIÓN · Escenario C — Contrastes t y Wilcoxon", "DEMOSTRACIÓN — DATOS SINTÉTICOS. Cambios positivos, negativos y empates.", spec_c, ("t", "wilcoxon")),
        "D": ("DEMOSTRACIÓN · Escenario D — Casos límite extremos", "DEMOSTRACIÓN — DATOS SINTÉTICOS. Cambio cero, varianza nula y n insuficiente.", spec_d, ("auto",)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="demo")
    parser.add_argument("--scenario", choices=("all", "A", "B", "C", "D"), default="all")
    parser.add_argument("--recreate", action="store_true")
    args = parser.parse_args()
    if args.profile != "demo":
        raise SystemExit("Los escenarios A–D son exclusivamente para el perfil demo (http://localhost:4280)")

    creds = load_demo_credentials()
    with client() as admin, client() as teacher, client() as researcher:
        for c, role in ((admin, "admin"), (teacher, "teacher"), (researcher, "researcher")):
            login_with_retry(c, creds[role])

        existing = req(researcher, "GET", "research/studies").json()
        seed_study = next((s for s in existing if SEED_TITLE_MARKER in s["title"]), None)
        shared = ensure_indexed_material(admin, teacher, researcher)

        specs_map = scenario_specs()
        keys = ["A", "B", "C", "D"] if args.scenario == "all" else [args.scenario]
        results = {}
        for code in keys:
            title, desc, spec, methods = specs_map[code]
            prior = next((s for s in existing if s["title"] == title and s["state"] == "closed"), None)
            if prior and not args.recreate:
                cohorts = req(researcher, "GET", f"research/studies/{prior['id']}").json()["cohorts"]
                exp = next(c for c in cohorts if c["track"] == "experimental")
                runs = req(researcher, "GET", f"research/studies/{prior['id']}/cohorts/{exp['id']}/analysis/runs").json()
                detailed_runs = []
                for r in runs:
                    det = req(researcher, "GET", f"research/studies/{prior['id']}/cohorts/{exp['id']}/analysis/runs/{r['id']}").json()
                    paar_res = det["result"]["variables"]["paar"]
                    detailed_runs.append({
                        "run_id": det["id"],
                        "method": det["options"]["method"],
                        "flow": det["result"]["flow"],
                        "test": paar_res["test"],
                        "assumptions": paar_res["assumptions"],
                        "signs": paar_res["signs"],
                        "change": paar_res["change"],
                        "decision": paar_res["decision"],
                        "warnings": paar_res["warnings"],
                    })
                results[code] = {
                    "scenario": code,
                    "title": title,
                    "study_id": prior["id"],
                    "cohort_id": exp["id"],
                    "reused": True,
                    "runs": detailed_runs,
                }
            else:
                results[code] = create_scenario(code, title, desc, admin, teacher, researcher, shared, spec, methods)

    out_path = ROOT / ".local/qa-phase7/escenarios-abcd.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "seed_20261130_preserved": {
            "found": seed_study is not None,
            "id": seed_study["id"] if seed_study else None,
            "state": seed_study["state"] if seed_study else None,
        },
        "scenarios": results,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

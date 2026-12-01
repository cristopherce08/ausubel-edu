#!/usr/bin/env python3
"""Prepara y verifica el modo sustentación únicamente en el perfil de demostración."""
import argparse
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://localhost:4280"
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

from conftest import DemoCredentials  # noqa: E402
from synthetic_documents import ARGUMENTATION, COHESION, LINEAR_EQUATIONS, PHOTOSYNTHESIS, PROPORTIONALITY, WATER, docx  # noqa: E402


CORPUS = [
    ("DEMOSTRACIÓN · Sustentación · Ciencia y Tecnología", "Agua y ecosistemas", "El ciclo del agua", WATER),
    ("DEMOSTRACIÓN · Sustentación · Ciencia y Tecnología", "Agua y ecosistemas", "Fotosíntesis", PHOTOSYNTHESIS),
    ("DEMOSTRACIÓN · Sustentación · Matemática", "Razones y proporcionalidad", "Proporcionalidad directa", PROPORTIONALITY),
    ("DEMOSTRACIÓN · Sustentación · Matemática", "Álgebra inicial", "Ecuaciones lineales", LINEAR_EQUATIONS),
    ("DEMOSTRACIÓN · Sustentación · Comunicación", "Lectura argumentativa", "Tesis y evidencias", ARGUMENTATION),
    ("DEMOSTRACIÓN · Sustentación · Comunicación", "Redacción académica", "Cohesión textual", COHESION),
]


def load_credentials() -> list[dict]:
    path = ROOT / ".local/demo-credentials.json"
    if not path.is_file():
        raise SystemExit("Falta .local/demo-credentials.json; ejecuta primero make configure-demo")
    return json.loads(path.read_text())


def req(c: httpx.Client, method: str, path: str, expected: int | tuple[int, ...] = 200, **kwargs):
    res = c.request(method, f"/api/{path}", **kwargs)
    allowed = (expected,) if isinstance(expected, int) else expected
    if res.status_code not in allowed:
        raise RuntimeError(f"{method} /api/{path} devolvió {res.status_code}: {res.text[:240]}")
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="demo", help="Solo admite 'demo'")
    parser.add_argument("--hide-credentials", action="store_true", help="Oculta credenciales en la salida de consola")
    args = parser.parse_args()
    if args.profile != "demo":
        raise SystemExit("BLOQUEADO: El modo sustentación nunca opera sobre el perfil institutional.")

    # Asegura que el perfil demo local esté levantado y saludable sin tocar institutional.
    subprocess.run(["docker", "compose", "--profile", "demo", "up", "-d", "--wait"], cwd=ROOT, check=True)

    creds_list = load_credentials()
    creds = {row["role"]: row for row in creds_list}

    with (
        httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, trust_env=False, timeout=60) as admin,
        httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, trust_env=False, timeout=60) as teacher,
        httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, trust_env=False, timeout=60) as student,
        httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, trust_env=False, timeout=60) as researcher,
    ):
        for c, role in ((admin, "admin"), (teacher, "teacher"), (student, "student"), (researcher, "researcher")):
            req(c, "POST", "auth/login", json=DemoCredentials(code=creds[role]["code"], password=creds[role]["password"]))

        accounts = {row["code"]: row for row in req(admin, "GET", "academic/accounts").json()}
        teacher_id = accounts[creds["teacher"]["code"]]["id"]
        student_id = accounts[creds["student"]["code"]]["id"]
        grades = req(admin, "GET", "academic/catalog/grades").json()
        grade_id = next(g["id"] for g in grades if g["values"]["ordinal"] == 4)
        periods = req(admin, "GET", "academic/catalog/periods").json()
        period = next((p for p in periods if p["values"]["name"] == "DEMOSTRACIÓN · Periodo Sustentación"), None)
        if not period:
            period = req(admin, "POST", "academic/catalog/periods", 201, json={
                "name": "DEMOSTRACIÓN · Periodo Sustentación",
                "starts_on": "2026-03-01",
                "ends_on": "2026-12-20",
            }).json()
        sections = req(admin, "GET", "academic/catalog/sections").json()
        section = next((s for s in sections if s["values"]["name"] == "DEMOSTRACIÓN · 4to Sustentación" and s["values"]["period_id"] == period["id"]), None)
        if not section:
            section = req(admin, "POST", "academic/catalog/sections", 201, json={
                "name": "DEMOSTRACIÓN · 4to Sustentación",
                "period_id": period["id"],
                "grade_id": grade_id,
            }).json()
        enrollments = req(admin, "GET", "academic/catalog/enrollments").json()
        if not any(e["values"]["student_id"] == student_id and e["values"]["section_id"] == section["id"] and e["values"]["active"] for e in enrollments):
            req(admin, "POST", "academic/catalog/enrollments", 201, json={"student_id": student_id, "section_id": section["id"]})

        subjects = {s["values"]["name"]: s["id"] for s in req(admin, "GET", "academic/catalog/subjects").json()}
        curricula = {(c["values"]["grade_id"], c["values"]["subject_id"]): c["id"] for c in req(admin, "GET", "academic/catalog/curricula").json()}
        offerings = {(o["values"]["section_id"], o["values"]["grade_subject_id"]): o["id"] for o in req(admin, "GET", "academic/catalog/offerings").json()}
        teachings = {(t["values"]["teacher_id"], t["values"]["offering_id"]) for t in req(admin, "GET", "academic/catalog/teaching").json()}
        units = {(u["values"]["grade_subject_id"], u["values"]["name"]): u["id"] for u in req(admin, "GET", "academic/catalog/units").json()}
        topics = {(t["values"]["unit_id"], t["values"]["name"]): t["id"] for t in req(admin, "GET", "academic/catalog/topics").json()}

        indexed_summary = []
        primary_scope = None
        for subj_name, unit_name, topic_name, body in CORPUS:
            sid = subjects.get(subj_name) or req(admin, "POST", "academic/catalog/subjects", 201, json={"name": subj_name}).json()["id"]
            subjects[subj_name] = sid
            gs_id = curricula.get((grade_id, sid)) or req(admin, "POST", "academic/catalog/curricula", 201, json={"grade_id": grade_id, "subject_id": sid}).json()["id"]
            curricula[(grade_id, sid)] = gs_id
            off_id = offerings.get((section["id"], gs_id)) or req(admin, "POST", "academic/catalog/offerings", 201, json={"section_id": section["id"], "grade_subject_id": gs_id}).json()["id"]
            offerings[(section["id"], gs_id)] = off_id
            if (teacher_id, off_id) not in teachings:
                req(admin, "POST", "academic/catalog/teaching", 201, json={"teacher_id": teacher_id, "offering_id": off_id})
                teachings.add((teacher_id, off_id))
            uid = units.get((gs_id, unit_name)) or req(admin, "POST", "academic/catalog/units", 201, json={"name": unit_name, "grade_subject_id": gs_id}).json()["id"]
            units[(gs_id, unit_name)] = uid
            tid = topics.get((uid, topic_name)) or req(admin, "POST", "academic/catalog/topics", 201, json={"name": topic_name, "unit_id": uid}).json()["id"]
            topics[(uid, topic_name)] = tid

            mats = req(teacher, "GET", "library/materials", params={"grade_subject_id": gs_id}).json()
            ver = next(
                (v for m in mats for v in m.get("versions", []) if v["approval"] == "approved" and v["technical"] == "indexed" and m["topic_id"] == tid),
                None,
            )
            if not ver:
                doc_title = f"DEMOSTRACIÓN · {topic_name}"
                content = docx(doc_title, body)
                up = req(
                    teacher, "POST", "library/upload", 201,
                    data={
                        "grade_subject_id": gs_id, "unit_id": uid, "topic_id": tid,
                        "title": doc_title, "description": "Material de sustentación — DEMOSTRACIÓN",
                        "provenance": "Equipo Ausubel Demo",
                    },
                    files={"file": (f"{topic_name.lower().replace(' ', '-')}.docx", content, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                ).json()
                vid = up["version_id"]
                deadline = monotonic() + 45
                while monotonic() < deadline:
                    st = req(teacher, "GET", f"library/versions/{vid}").json()
                    if st["technical"] == "extracted":
                        break
                    sleep(0.3)
                req(teacher, "POST", f"library/versions/{vid}/approve")
                while monotonic() < deadline:
                    st = req(teacher, "GET", f"library/versions/{vid}").json()
                    if st["technical"] == "indexed":
                        ver = st
                        break
                    sleep(0.3)
            indexed_summary.append({"subject": subj_name, "topic": topic_name, "version_id": ver.get("version_id") or ver.get("id")})
            if primary_scope is None:
                primary_scope = {"offering_id": off_id, "unit_id": uid, "topic_id": tid}

        # Meta y sesión programada de demostración (sin bloquear sesiones en ejecución)
        goals = req(student, "GET", "planning/goals").json()
        sample_goal = next((g for g in goals if g["title"] == "DEMOSTRACIÓN · Comprender el ciclo del agua"), None)
        if not sample_goal:
            sample_goal = req(student, "POST", "planning/goals", 201, json={
                "title": "DEMOSTRACIÓN · Comprender el ciclo del agua",
                "description": "Meta lista para demostración en sustentación académica.",
                "offering_id": primary_scope["offering_id"],
                "unit_id": primary_scope["unit_id"],
                "topic_id": primary_scope["topic_id"],
                "scheduled_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
                "duration_minutes": 25,
                "strategy": "Elaborar esquema y verificar con pistas del tutor",
                "resources": "Ficha del ciclo del agua",
                "criterion": "Explico evaporación, condensación y precipitación con mis palabras",
                "subgoals": [{"title": "Identificar fases del ciclo"}, {"title": "Comprobar comprensión con ejemplo"}],
            }).json()

        sessions = req(student, "GET", "study/sessions").json()
        sample_session = next((s for s in sessions if s["goal_id"] == sample_goal["id"] and s["phase"] == "scheduled"), None)
        if not sample_session:
            sample_session = req(student, "POST", "study/sessions", 201, json={
                "goal_id": sample_goal["id"],
                "mode": "demo",
                "request_id": str(uuid4()),
            }).json()

        # Verificar estudio y corrida estadística disponibles en modo demo
        studies = req(researcher, "GET", "research/studies").json()
        closed_studies = [s for s in studies if s["state"] == "closed" and s["synthetic"]]
        ready_run = None
        for st in closed_studies:
            detail = req(researcher, "GET", f"research/studies/{st['id']}").json()
            exp = next((c for c in detail["cohorts"] if c["track"] == "experimental"), None)
            if not exp:
                continue
            runs = req(researcher, "GET", f"research/studies/{st['id']}/cohorts/{exp['id']}/analysis/runs").json()
            if runs:
                ready_run = {"study_id": st["id"], "study_title": st["title"], "cohort_id": exp["id"], "run_id": runs[0]["id"]}
                break

        preheat = req(admin, "POST", "health/preheat").json()

    status = {
        "mode": "SUSTENTACIÓN DEMO (perfil institutional intacto)",
        "url": ORIGIN,
        "prepared_at": datetime.now(UTC).isoformat(),
        "models": {
            "ollama_available": preheat["ollama_available"],
            "preparation_state": preheat["preparation_state"],
            "chat_model": preheat["chat_model"],
            "chat_loaded": preheat["chat_loaded"],
            "embed_model": preheat["embed_model"],
            "embed_loaded": preheat["embed_loaded"],
            "elapsed_ms": preheat["elapsed_ms"],
        },
        "curriculum_materials_ready": len(indexed_summary),
        "sample_goal_id": sample_goal["id"],
        "sample_session_id": sample_session["id"],
        "sample_session_phase": sample_session["phase"],
        "research_demo_run": ready_run,
    }
    out_file = ROOT / ".local/qa-phase7/sustentacion-estado.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n")

    print("=" * 64)
    print("MODO SUSTENTACIÓN — AUSUBEL EDU (SOLO DEMO LOCAL)")
    print("=" * 64)
    print(f"URL de demostración : {ORIGIN}")
    print(f"Modelos precalentados: {preheat['chat_model']} + {preheat['embed_model']} ({preheat['preparation_state']}, {preheat['elapsed_ms']} ms)")
    print(f"Materiales indexados : {len(indexed_summary)} (Ciencia, Matemática, Comunicación)")
    print(f"Meta/Sesión lista    : {sample_goal['id']} / {sample_session['id']} ({sample_session['phase']})")
    if ready_run:
        print(f"Estudio/Corrida lista: {ready_run['study_title']} -> run {ready_run['run_id']}")
    if not args.hide_credentials:
        print("-" * 64)
        print("CREDENCIALES FICTICIAS DE DEMOSTRACIÓN (uso exclusivo en defensa):")
        for row in creds_list:
            print(f"  {row['role']:10s} | {row['code']:10s} | {row['password']}")
    print("=" * 64)


if __name__ == "__main__":
    main()

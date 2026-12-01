from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from math import ceil
import json
import os
from pathlib import Path
import secrets
from statistics import mean, median
import subprocess
from time import perf_counter
from uuid import uuid4

import httpx
import pytest

from conftest import DemoCredentials, ROOT
from synthetic_documents import (
    ARGUMENTATION, COHESION, LINEAR_EQUATIONS, PHOTOSYNTHESIS, PROPORTIONALITY, WATER, docx,
)
from test_phase2 import await_version, client_for, indexed, request, sample, scoped, upload
from test_phase3 import action, schedule, turn
from test_phase4_benchmark import resources


SUBJECT_CORPUS = [
    (
        "Ciencia y Tecnología", "Agua y ecosistemas", "Fotosíntesis",
        PHOTOSYNTHESIS,
        "¿Qué papel cumple la clorofila y qué productos genera la planta durante la fotosíntesis?",
        ("clorofila", "glucosa", "oxígeno", "fotosíntesis"),
    ),
    (
        "Matemática", "Razones y proporcionalidad", "Proporcionalidad directa",
        PROPORTIONALITY,
        "¿Cómo compruebo con el cociente si dos magnitudes tienen proporcionalidad directa?",
        ("cociente", "constante", "proporcional", "origen"),
    ),
    (
        "Matemática", "Álgebra inicial", "Ecuaciones lineales",
        LINEAR_EQUATIONS,
        "¿Qué pasos equivalentes aplico para despejar la incógnita en una ecuación lineal?",
        ("incógnita", "miembros", "igualdad", "comprobar"),
    ),
    (
        "Comunicación", "Lectura argumentativa", "Tesis y evidencias",
        ARGUMENTATION,
        "¿Cómo distingo una tesis de las evidencias verificables que sostienen un argumento?",
        ("tesis", "evidencia", "razones", "postura"),
    ),
    (
        "Comunicación", "Redacción académica", "Cohesión textual",
        COHESION,
        "¿Para qué sirven los conectores lógicos de causa y contraste en un párrafo?",
        ("conectores", "cohesión", "oposición", "consecuencia"),
    ),
]


def build_corpus(sample):
    admin = sample["admin"]
    teacher_id = next(item["id"] for item in request(admin, "GET", "academic/accounts").json() if item["role"] == "teacher")
    subjects_cache = {}
    units_cache = {}
    entries = []
    for subj_name, unit_name, topic_name, body, question, terms in SUBJECT_CORPUS:
        if subj_name not in subjects_cache:
            sid = request(admin, "POST", "academic/catalog/subjects", 201, json={"name": f"{subj_name} {sample['mark']}"}).json()["id"]
            cid = request(admin, "POST", "academic/catalog/curricula", 201, json={"grade_id": sample["grade"], "subject_id": sid}).json()["id"]
            oid = request(admin, "POST", "academic/catalog/offerings", 201, json={"section_id": sample["section"], "grade_subject_id": cid}).json()["id"]
            request(admin, "POST", "academic/catalog/teaching", 201, json={"teacher_id": teacher_id, "offering_id": oid})
            subjects_cache[subj_name] = (cid, oid)
        cid, oid = subjects_cache[subj_name]
        if (subj_name, unit_name) not in units_cache:
            uid = request(admin, "POST", "academic/catalog/units", 201, json={"name": unit_name, "grade_subject_id": cid}).json()["id"]
            units_cache[(subj_name, unit_name)] = uid
        uid = units_cache[(subj_name, unit_name)]
        tid = request(admin, "POST", "academic/catalog/topics", 201, json={"name": topic_name, "unit_id": uid}).json()["id"]
        scope = {**sample, "context": cid, "unit": uid, "topic": tid, "offering": oid}
        title = f"DEMOSTRACIÓN · {topic_name} {sample['mark']}"
        ver = upload(scope, title, docx(title, body), extension="docx", topic=tid)["version_id"]
        await_version(scope, ver, "extracted")
        request(sample["teacher"], "POST", f"library/versions/{ver}/approve")
        await_version(scope, ver, "indexed")
        entries.append((subj_name, topic_name, scope, question, terms, ver))
    return entries


def summarize(rows):
    ordered_all = sorted(row["wall_client_ms"] for row in rows)
    good = [row for row in rows if row.get("outcome") == "generated"]
    def stats(values):
        s = sorted(values)
        return {
            "mean": round(mean(s), 1), "median": round(median(s), 1),
            "p95": s[ceil(0.95 * len(s)) - 1], "max": s[-1],
        } if s else None
    return {
        "total": len(rows),
        "attended": len(good),
        "rejected": sum(row.get("outcome") == "capacity" or row.get("queue_outcome") in {"queue_full", "queue_timeout", "actor_busy"} for row in rows),
        "cancelled": sum(row.get("outcome") in {"cancelled", "disconnected"} for row in rows),
        "timeouts": sum("timeout" in str(row.get("outcome", "")) for row in rows),
        "errors": sum(row.get("outcome") not in {"generated", "capacity", "cancelled", "disconnected"} for row in rows),
        "wall_all_ms": stats(ordered_all),
        "wall_valid_ms": stats([row["wall_client_ms"] for row in good]),
        "total_server_ms": stats([row["total_ms"] for row in good if "total_ms" in row]),
        "queue_ms": stats([row["queue_ms"] for row in good if "queue_ms" in row]),
        "retrieval_ms": stats([row["retrieval_ms"] for row in good if "retrieval_ms" in row]),
        "generation_ms": stats([row["generation_ms"] for row in good if "generation_ms" in row]),
        "output_validation_ms": stats([row["output_validation_ms"] for row in good if "output_validation_ms" in row]),
    }


@pytest.mark.skipif(os.environ.get("AUSUBEL_PHASE7_BENCHMARK") != "1", reason="Evaluación controlada de Fase 7")
def test_phase7_cp08_stability_and_performance(sample, indexed):
    assert sample["origin"] == "http://localhost:4280"
    out_dir = ROOT / ".local/qa-phase7"
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus = [
        ("Ciencia y Tecnología", "El ciclo del agua", sample,
         "¿Cómo se evaporan y condensan el agua y el vapor para formar nubes?",
         ("vapor", "evapora", "condensa", "nubes"), indexed[0]["version_id"]),
        *build_corpus(sample),
    ]

    # 1. Estabilidad CP-08: al menos 30 ensayos representativos en 3 áreas y 4 niveles de pista
    cp08_trials = []
    request(sample["admin"], "POST", "health/preheat")
    with ExitStack() as cp_stack:
        cp_secret = secrets.token_urlsafe(22)
        cp_acc = request(sample["admin"], "POST", "academic/accounts", 201, json={
            "password": cp_secret, "role": "researcher",
        }).json()
        cp_op = cp_stack.enter_context(client_for(sample["origin"]))
        request(cp_op, "POST", "auth/login", json=DemoCredentials(code=cp_acc["code"], password=cp_secret))

        for subj, topic_name, scope, query, terms, _ in corpus:
            for level in (1, 2, 3, 4):
                t0 = perf_counter()
                reply, stages = turn(cp_op, "tutor/lab/turns", query, intent="hint", level=level, **scoped(scope))
                wall_ms = round((perf_counter() - t0) * 1000)
                m = reply.get("metrics") or {}
                cp08_trials.append({
                    "subject": subj, "topic": topic_name, "intent": "hint", "level": level,
                    "status": reply["status"], "knowledge": reply["knowledge"],
                    "outcome": m.get("outcome"), "attempts": m.get("generation_attempts"),
                    "initial_gate": m.get("initial_output_gate"), "retry_reason": m.get("retry_reason"),
                    "retry_status": m.get("retry_status"), "wall_client_ms": wall_ms,
                    "total_ms": m.get("total_ms"), "references": len(reply["references"]),
                })
            for intent_name, prompt_text in (
                ("attempt", f"Creo que en {topic_name.lower()} se aplica la idea principal. ¿Qué debo comprobar?"),
                ("verify", query),
            ):
                t0 = perf_counter()
                reply, _ = turn(cp_op, "tutor/lab/turns", prompt_text, intent=intent_name, **scoped(scope))
                wall_ms = round((perf_counter() - t0) * 1000)
                m = reply.get("metrics") or {}
                cp08_trials.append({
                    "subject": subj, "topic": topic_name, "intent": intent_name, "level": reply["hint_level"],
                    "status": reply["status"], "knowledge": reply["knowledge"],
                    "outcome": m.get("outcome"), "attempts": m.get("generation_attempts"),
                    "initial_gate": m.get("initial_output_gate"), "retry_reason": m.get("retry_reason"),
                    "retry_status": m.get("retry_status"), "wall_client_ms": wall_ms,
                    "total_ms": m.get("total_ms"), "references": len(reply["references"]),
                })

    cp08_summary = {
        "total_trials": len(cp08_trials),
        "sufficient_ready": sum(t["status"] == "ready" and t["knowledge"] == "sufficient" for t in cp08_trials),
        "initial_success": sum(t["attempts"] == 1 and t["status"] == "ready" and t["knowledge"] == "sufficient" for t in cp08_trials),
        "retried": sum((t["attempts"] or 0) > 1 for t in cp08_trials),
        "retry_recovered": sum((t["attempts"] or 0) > 1 and t["knowledge"] == "sufficient" for t in cp08_trials),
        "rejected_outputs": sum(t["outcome"] == "rejected_output" for t in cp08_trials),
        "insufficient_retrievals": sum(t["outcome"] in {"insufficient_knowledge", "unsupported_model"} for t in cp08_trials),
        "errors": sum(t["status"] == "failed" for t in cp08_trials),
        "mean_wall_ms": round(mean(t["wall_client_ms"] for t in cp08_trials), 1),
        "p95_wall_ms": sorted(t["wall_client_ms"] for t in cp08_trials)[ceil(0.95 * len(cp08_trials)) - 1],
        "trials": cp08_trials,
    }
    (out_dir / "cp08-stability.json").write_text(json.dumps(cp08_summary, indent=2, ensure_ascii=False) + "\n")

    # 2. Evaluación final de rendimiento y concurrencia
    questions = [item[3] for item in corpus]
    scopes = [item[2] for item in corpus]
    res_samples = {"initial": resources()}
    groups = {}

    with ExitStack() as stack:
        operators = []
        for _ in range(10):
            secret = secrets.token_urlsafe(22)
            acc = request(sample["admin"], "POST", "academic/accounts", 201, json={
                "password": secret, "role": "researcher",
            }).json()
            c = stack.enter_context(client_for(sample["origin"]))
            request(c, "POST", "auth/login", json=DemoCredentials(code=acc["code"], password=secret))
            operators.append(c)

        def invoke(client, idx):
            t0 = perf_counter()
            try:
                reply, stages = turn(client, "tutor/lab/turns", questions[idx % len(questions)], **scoped(scopes[idx % len(scopes)]))
                m = reply.get("metrics") or {"outcome": reply["status"]}
                return {**m, "stages": stages, "wall_client_ms": round((perf_counter() - t0) * 1000)}
            except httpx.TransportError as exc:
                return {"outcome": "transport_timeout" if isinstance(exc, httpx.TimeoutException) else "transport_error",
                        "wall_client_ms": round((perf_counter() - t0) * 1000)}

        for model in ("bge-m3:latest", "qwen3:4b"):
            subprocess.run(["ollama", "stop", model], check=True, capture_output=True, timeout=15,
                           env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"})
        groups["cold_1"] = [invoke(operators[0], 0)]
        preheat = request(sample["admin"], "POST", "health/preheat").json()
        groups["warm_post_preheat_1"] = [invoke(operators[0], 0)]

        with ThreadPoolExecutor(max_workers=10) as pool:
            for width in (1, 2, 4, 8, 10):
                res_samples[f"concurrency_{width}"] = resources()
                futs = [pool.submit(invoke, operators[i], i) for i in range(width)]
                groups[f"concurrency_{width}"] = [f.result() for f in futs]

            dist_rows = []
            for wave in range(15):
                if wave % 5 == 0:
                    res_samples[f"distributed_{wave}"] = resources()
                futs = [pool.submit(invoke, operators[(wave * 2 + j) % 10], wave * 2 + j) for j in range(2)]
                dist_rows.extend(f.result() for f in futs)
            groups["distributed_30"] = dist_rows
        res_samples["final"] = resources()

    perf_report = {
        "preheat": preheat,
        "summary": {key: summarize(rows) for key, rows in groups.items()},
        "resources": res_samples,
        "samples": groups,
    }
    (out_dir / "rendimiento-final.json").write_text(json.dumps(perf_report, indent=2, ensure_ascii=False) + "\n")

    assert cp08_summary["total_trials"] >= 30
    assert groups["cold_1"][0]["model_state"] == "cold"
    assert len(groups["distributed_30"]) == 30

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from math import ceil
import os
import re
import secrets
from statistics import mean, median
import subprocess
from time import perf_counter

import httpx
import pytest

from conftest import DemoCredentials
from test_phase2 import await_version, client_for, indexed, request, sample, scoped, upload
from synthetic_documents import docx
from test_phase3 import QUERY, turn
from test_phase3_benchmark import QUESTIONS, report
from test_phase4 import evidence


CORPUS = [
    (
        "Matemática", "Razones y proporcionalidad", "Proporcionalidad directa",
        "Dos magnitudes son directamente proporcionales si al multiplicar una por un factor la otra se multiplica por el mismo factor. "
        "El cociente entre una medida y su par permanece constante. Si tres sobres cuestan seis soles, cada sobre corresponde a dos soles. "
        "Un gráfico de magnitudes directamente proporcionales muestra una línea recta que pasa por el origen. Una cantidad inicial distinta de cero cambia esa relación.",
        "¿Cómo puedo comprobar con un cociente que los precios de los sobres son directamente proporcionales?",
        ("propor", "cociente", "factor"),
    ),
    (
        "Comunicación", "Lectura argumentativa", "Tesis y evidencias",
        "En un texto argumentativo, la tesis expresa la postura principal que se quiere sostener. Una evidencia aporta un hecho, dato o ejemplo verificable que respalda una razón. "
        "Una afirmación repetida no se vuelve evidencia. Para evaluar una fuente, comprueba su procedencia, qué afirma y cómo se relaciona con la tesis. "
        "La evidencia puede ser insuficiente si es un caso aislado o si proviene de un contexto distinto.",
        "¿Cómo diferencio la tesis de una evidencia que sostiene la postura principal de un texto argumentativo?",
        ("tesis", "evidencia", "postura"),
    ),
]


def resources():
    output = subprocess.check_output(["memory_pressure", "-Q"], text=True, timeout=10)
    free = re.search(r"free percentage: (\d+)%", output)
    if not free:
        raise RuntimeError("No fue posible medir presión de memoria")
    models = subprocess.run(["ollama", "ps"], env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"},
                            text=True, capture_output=True, timeout=6, check=True).stdout.strip()
    return {"macos_memory_free_percent": int(free[1]), "ollama_ps": models}


def additional_corpus(sample):
    admin = sample["admin"]
    result = []
    for label, unit, topic, document, query, terms in CORPUS:
        def create(kind, **values):
            return request(admin, "POST", f"academic/catalog/{kind}", 201, json=values).json()["id"]
        subject = create("subjects", name=f"{label} {sample['mark']}")
        context = create("curricula", grade_id=sample["grade"], subject_id=subject)
        offering = create("offerings", section_id=sample["section"], grade_subject_id=context)
        teacher = next(item["id"] for item in request(admin, "GET", "academic/accounts").json() if item["role"] == "teacher")
        create("teaching", teacher_id=teacher, offering_id=offering)
        unit_id = create("units", name=unit, grade_subject_id=context)
        topic_id = create("topics", name=topic, unit_id=unit_id)
        scope = {**sample, "context": context, "unit": unit_id, "topic": topic_id}
        title = f"DEMOSTRACIÓN · {topic} {sample['mark']}"
        version = upload(scope, title, docx(title, document), extension="docx", topic=topic_id)["version_id"]
        await_version(scope, version, "extracted")
        request(sample["teacher"], "POST", f"library/versions/{version}/approve")
        await_version(scope, version, "indexed")
        result.append((label, scope, query, terms, version))
    return result


@pytest.mark.skipif(os.environ.get("AUSUBEL_TUTOR_BENCHMARK") != "1", reason="Carga local explícita")
def test_phase4_performance_and_original_corpus(sample, indexed):
    assert sample["origin"] == "http://localhost:4280"
    cases = [("Ciencia y Tecnología", sample, QUERY, ("vapor", "evapora", "condensa"), indexed[0]["version_id"])]
    cases.extend(additional_corpus(sample))
    path = "tutor/lab/turns"
    groups = {}
    resource_samples = {}
    quality = []
    stopped = None
    try:
        with ExitStack() as stack:
            operators = []
            for _ in range(8):
                secret = secrets.token_urlsafe(24)
                record = request(sample["admin"], "POST", "academic/accounts", 201, json={
                    "password": secret, "role": "researcher",
                }).json()
                operator = stack.enter_context(client_for(sample["origin"]))
                request(operator, "POST", "auth/login", json=DemoCredentials(code=record["code"], password=secret))
                operators.append(operator)

            def run(client, context, question, preset="focused"):
                start = perf_counter()
                try:
                    reply, _ = turn(client, path, question, configuration=preset, **scoped(context))
                except httpx.TransportError as error:
                    return None, {"outcome": "transport_timeout" if isinstance(error, httpx.TimeoutException) else "transport_error",
                                  "wall_client_ms": round((perf_counter() - start) * 1000)}
                stats = reply["metrics"] or {"outcome": reply["status"]}
                return reply, {**stats, "wall_client_ms": round((perf_counter() - start) * 1000)}

            def check(name):
                resource_samples[name] = resources()
                if resource_samples[name]["macos_memory_free_percent"] < 25:
                    raise RuntimeError("Prueba detenida por señal de presión de memoria")

            check("initial")
            for model in ("bge-m3:latest", "qwen3:4b"):
                subprocess.run(["ollama", "stop", model], check=True, capture_output=True, timeout=15,
                               env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"})
            groups["cold"] = [run(operators[0], sample, QUERY)[1]]
            request(sample["student"], "POST", "tutor/lab/preheat", 403)
            groups["preheat"] = request(operators[0], "POST", "tutor/lab/preheat").json()
            for label, context, query, terms, version in cases:
                for preset in ("focused", "exploratory"):
                    reply, metrics = run(operators[0], context, query, preset)
                    if reply is None:
                        quality.append({"subject": label, "preset": preset, "outcome": metrics["outcome"],
                                        "expected_citation_verified": False})
                        continue
                    text = (reply["message"] or "") + " " + (reply["guiding_question"] or "")
                    file_path = f"/api/library/versions/{version}/file"
                    quality.append({
                        "subject": label, "preset": preset, "query": query, "message": reply["message"],
                        "question": reply["guiding_question"], "strategy": reply["strategy"], "outcome": metrics["outcome"],
                        "socratic_question": bool(reply["guiding_question"] and reply["guiding_question"].endswith("?")),
                        "topic_terms_present": any(term in text.lower() for term in terms),
                        "references": reply["references"],
                        "expected_citation_verified": any(source["url"].endswith(file_path) for source in reply["references"]),
                        "verbatim_repetition": bool(reply["guiding_question"] and reply["guiding_question"].lower().strip("¿? ") in (reply["message"] or "").lower()),
                    })
            with ThreadPoolExecutor(max_workers=8) as pool:
                for width in (1, 2, 4, 8):
                    label = f"concurrency_{width}"
                    check(label)
                    futures = [pool.submit(run, operators[i], sample, QUESTIONS[i%len(QUESTIONS)]) for i in range(width)]
                    groups[label] = [job.result()[1] for job in futures]
                groups["distributed_30"] = []
                for wave in range(15):
                    if wave % 3 == 0:
                        check(f"distributed_{wave}")
                    futures = [pool.submit(run, operators[(wave+i)%8], sample, QUESTIONS[(wave+i)%len(QUESTIONS)]) for i in range(2)]
                    groups["distributed_30"].extend(job.result()[1] for job in futures)
            check("final")
    except RuntimeError as error:
        stopped = str(error)
    finally:
        samples = {name: rows for name, rows in groups.items() if isinstance(rows, list)}
        def summary(rows):
            values = sorted(row["wall_client_ms"] for row in rows)
            return {**report(rows), "timeouts": sum(row["outcome"] in {"timeout", "model_timeout", "transport_timeout"} for row in rows),
                    "wall_all_ms": {"mean": round(mean(values), 1), "median": median(values),
                                    "p95": values[ceil(.95*len(values))-1]} if values else None}

        evidence("rendimiento", {
            "summary": {name: summary(rows) for name, rows in samples.items()},
            "samples": samples, "preheat": groups.get("preheat"), "resources": resource_samples, "stopped": stopped,
        })
        evidence("rubrica-corpus", {"cases": quality, "human_pedagogical_validation": "pending"})
    assert stopped is None, stopped
    assert len(groups["distributed_30"]) == 30
    assert groups["cold"][0]["embedding_state"] == groups["cold"][0]["model_state"] == "cold"
    assert any(row["expected_citation_verified"] for row in quality)

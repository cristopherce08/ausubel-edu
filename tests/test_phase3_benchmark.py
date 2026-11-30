from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from math import ceil
import os
import secrets
from statistics import mean, median
import subprocess
from time import perf_counter

import pytest

from conftest import DemoCredentials
from test_phase2 import client_for, indexed, request, sample, scoped
from test_phase3 import QUERY, evidence, turn


QUESTIONS = [
    QUERY,
    "¿Qué detalle debo comprobar para distinguir la evaporación del agua y la condensación del vapor?",
    "¿Qué sucede entre la evaporación del agua por el sol y la formación de nubes?",
    "¿Cómo se relacionan la condensación en pequeñas gotas y la precipitación como lluvia?",
    "Si el agua se evapora por el calor solar, ¿qué siguiente paso explica la formación de nubes?",
]


def report(rows):
    def stats(values):
        ordered = sorted(values)
        return {
            "mean": round(mean(ordered), 1), "median": round(median(ordered), 1),
            "p95": ordered[ceil(.95 * len(ordered)) - 1],
        } if ordered else None

    good = [row for row in rows if row["outcome"] == "generated"]
    return {
        "n": len(rows), "errors": len(rows) - len(good),
        "outcomes": {name: sum(row["outcome"] == name for row in rows) for name in sorted({row["outcome"] for row in rows})},
        "total_server_ms": stats([row["total_ms"] for row in good]),
        "wall_client_ms": stats([row["wall_client_ms"] for row in good]),
        "first_token_ms": stats([row["first_token_ms"] for row in good]),
        "tokens_per_second": stats([row["tokens_per_second"] for row in good if row["tokens_per_second"] is not None]),
        "stage_medians_ms": {
            key: median([row[key] for row in good]) for key in (
                "input_validation_ms", "embedding_ms", "qdrant_ms", "verification_ms", "context_ms",
                "generation_ms", "output_validation_ms",
            )
        } if good else {},
    }


@pytest.mark.skipif(os.environ.get("AUSUBEL_TUTOR_BENCHMARK") != "1", reason="Carga controlada explícita")
def test_tutor_benchmark_real(sample, indexed):
    assert sample["origin"] == "http://localhost:4280"
    path = "tutor/lab/turns"
    with ExitStack() as resources:
        operators = []
        for _ in range(2):
            secret = secrets.token_urlsafe(22)
            record = request(sample["admin"], "POST", "academic/accounts", 201, json={
                "password": secret, "role": "researcher",
            }).json()
            operator = resources.enter_context(client_for(sample["origin"]))
            request(operator, "POST", "auth/login", json=DemoCredentials(code=record["code"], password=secret))
            operators.append(operator)

        def run(client, question, configuration="focused"):
            start = perf_counter()
            result, _ = turn(client, path, question, configuration=configuration, **scoped(sample))
            metrics = result["metrics"] or {"outcome": result["status"]}
            return {**metrics, "wall_client_ms": round((perf_counter() - start) * 1000)}

        for model in ("bge-m3:latest", "qwen3:4b"):
            subprocess.run(["ollama", "stop", model], check=True, capture_output=True, timeout=15,
                           env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"})
        cold = [run(operators[0], QUESTIONS[0])]
        sequential = [run(operators[index % 2], query) for index, query in enumerate(QUESTIONS)]
        variant = [run(operators[1], QUESTIONS[0], "exploratory")]
        waves = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for wave in range(15):
                jobs = [pool.submit(run, operator, QUESTIONS[(wave + index) % len(QUESTIONS)])
                        for index, operator in enumerate(operators)]
                waves.extend(job.result() for job in jobs)

    groups = {"cold": cold, "sequential": sequential, "exploratory": variant, "waves_of_two": waves}
    evidence("rendimiento", {
        "scenario": "30 consultas ficticias repartidas en 15 tandas, dos en paralelo por tanda.",
        "summary": {key: report(rows) for key, rows in groups.items()},
        "samples": groups,
    })
    assert cold[0]["model_state"] == "cold" and cold[0]["embedding_state"] == "cold"
    assert len(waves) == 30 and any(row["outcome"] == "generated" for row in waves)

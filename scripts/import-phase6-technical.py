"""Importa el benchmark efectivamente ejecutado y la regresión local del estudio demo."""
from argparse import ArgumentParser
import json
from pathlib import Path
from uuid import UUID

import httpx


ROOT = Path(__file__).resolve().parents[1]
RELEASE = "local-fases-04-05"


def import_evidence(study_id: UUID):
    origin = "http://localhost:4280"
    account = next(item for item in json.loads((ROOT/".local/demo-credentials.json").read_text()) if item["role"] == "researcher")
    path = f"/api/research/studies/{study_id}/technical"
    measured = json.loads((ROOT/".local/qa-phase4/rendimiento.json").read_text())
    old = (ROOT/".local/qa-phase5/regresion-http.log").read_text()
    repeated = (ROOT/".local/qa-phase5/regresion-cp08-http.log").read_text()
    assert "test_cp08" in old and "1 passed" in repeated
    assert measured["samples"]["cold"][0]["wall_client_ms"] > 3000
    with httpx.Client(base_url=origin, headers={"Origin": origin}, trust_env=False, timeout=15) as client:
        client.post("/api/auth/login", json={key: account[key] for key in ("code", "password")}).raise_for_status()
        existing = client.get(path, params={"release": RELEASE})
        existing.raise_for_status()
        if existing.json()["cases"] or existing.json()["latencies"]:
            raise SystemExit("La evidencia de esta versión ya fue importada")
        for i in range(1,19):
            status = "intermittent" if i == 8 else "partial" if i == 18 else "passed"
            client.post(path+"/cases", json={"code": f"CP-{i:02}", "status": status, "release": RELEASE,
                        "evidence": "QA05.REGRESION.HTTP"}).raise_for_status()
        count = 0
        for group, rows in measured["samples"].items():
            load = ("sequential" if group in {"cold", "concurrency_1"} else
                    "distributed" if group == "distributed_30" else "concurrent")
            for row in rows:
                outcome = row["outcome"]
                status = {"generated": "valid", "capacity": "rejected", "timeout": "timeout",
                          "provider_timeout": "timeout"}.get(outcome, "error")
                client.post(path+"/latencies", json={"status": status, "thermal": "cold" if group == "cold" else "warm",
                            "load": load, "elapsed_ms": row["wall_client_ms"], "release": RELEASE,
                            "evidence": f"QA04.{group}.{count+1}"}).raise_for_status()
                count += 1
        print(json.dumps({"cases":18,"latencies":count,"release":RELEASE,"source":"QA04 y QA05"}))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("study", type=UUID)
    import_evidence(parser.parse_args().study)

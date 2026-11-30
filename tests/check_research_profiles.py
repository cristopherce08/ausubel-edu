"""Verifica acceso a estudio y exportación cruzada con sesiones locales auténticas."""
import argparse
import json
from pathlib import Path

from conftest import DemoCredentials
from test_phase2 import client_for, request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("http_snapshot", type=Path)
    parser.add_argument("tls_snapshot", type=Path)
    paths = parser.parse_args()
    examples = [json.loads(p.read_text())["study"] for p in (paths.http_snapshot, paths.tls_snapshot)]
    reports = {}
    for i, (profile, origin, file) in enumerate([
        ("demo", "http://localhost:4280", ".local/demo-credentials.json"),
        ("institutional", "https://localhost:4443", ".local/institutional-credentials.json"),
    ]):
        account = next(item for item in json.loads(Path(file).read_text()) if item["role"] == "researcher")
        other = examples[1-i]
        foreign_cohort = other["cohorts"][0]["id"]
        with client_for(origin) as actor:
            request(actor, "POST", "auth/login", json=DemoCredentials(code=account["code"], password=account["password"]))
            request(actor, "GET", f"research/studies/{examples[i]['id']}")
            request(actor, "GET", f"research/studies/{other['id']}", 404)
            request(actor, "POST", f"research/studies/{other['id']}/cohorts/{foreign_cohort}/exports", 404,
                    json={"dataset": "participants", "purpose": "CI-AISLAMIENTO-PERFIL"})
        reports[profile] = {"own_study": 200, "other_study": 404, "other_export": 404}
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()

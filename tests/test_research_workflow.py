import csv
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from io import StringIO
import json
import os
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic, sleep
from uuid import uuid4

import pytest

from conftest import DemoCredentials
from research_fixtures import INSTRUCTIONS, PAAR_ITEMS, SEED, SUS_ITEMS, VERSION_NOTE, mock_answers
from test_phase2 import client_for, indexed, request, sample
from test_phase3 import PHASE_ROOT


def uid():
    return str(uuid4())


def build_program(sample, indexed):
    op = sample["researcher"]
    row = request(op, "POST", "study/programs", 201, json={
        "title": f"Intervención de demostración {sample['mark']}", "section_id": sample["section"],
    }).json()
    prog = "study/programs/" + row["id"]
    options = request(op, "GET", "study/programs/options", params={"section_id": sample["section"]}).json()
    teacher = next(item["id"] for item in options["teachers"] if item["offering_id"] == sample["offering"])
    start = datetime.now(UTC).replace(hour=14, minute=0, second=0, microsecond=0)
    start += timedelta(days=7-start.weekday())
    slots = [{"number": index+1, "offering_id": sample["offering"], "unit_id": sample["unit"], "topic_id": sample["topic"],
              "teacher_id": teacher, "version_id": indexed[0]["version_id"],
              "scheduled_at": (start + timedelta(days=(index//2)*7+(index%2)*2)).isoformat()} for index in range(12)]
    result = request(op, "PUT", prog + "/calendar", json={"slots": slots}).json()
    request(op, "PUT", prog + "/state", json={"status": "ready"})
    return row["id"], result["slots"]


def account_for(admin, origin, role, stack, secret=None):
    secret = secret or token_urlsafe(24)
    entry = request(admin, "POST", "academic/accounts", 201, json={"role": role, "password": secret}).json()
    result = stack.enter_context(client_for(origin))
    deadline = monotonic() + 65
    while True:
        response = result.post("/api/auth/login", json=DemoCredentials(code=entry["code"], password=secret))
        if response.status_code != 429 or monotonic() >= deadline:
            assert response.status_code == 200, f"Inicio de cuenta sintética devolvió {response.status_code}"
            break
        sleep(3)
    return entry, result


def send(client, q, values, submit=True, status=200, request_id=None):
    payload = {"version_id": q["version_id"], "revision": q["revision"], "request_id": request_id or uid(),
               "answers": [{"item_id": item["id"], "value": value} for item, value in zip(q["items"], values)]}
    return request(client, "POST" if submit else "PUT", f"research/questionnaires/{q['id']}" + ("/submit" if submit else ""),
                   status, json=payload).json()


@pytest.fixture(scope="module")
def science(sample, indexed):
    op = sample["researcher"]
    admin = sample["admin"]
    profile = request(op, "GET", "research/options").json()
    period = next(row["period_id"] for row in profile["sections"] if row["id"] == sample["section"])
    program_id, calendar = build_program(sample, indexed)
    study = request(op, "POST", "research/studies", 201, json={
        "title": "Demostración científica " + sample["mark"], "description": "Ensayo sintético de medición.",
        "section_id": sample["section"], "period_id": period, "program_id": program_id,
    }).json()
    root = "research/studies/" + study["id"]

    def target(state, expected=200):
        return request(op, "POST", root + "/state", expected, json={"state": state}).json()

    def cohort(kind, track, section=None, label=None):
        return request(op, "POST", root + "/cohorts", 201, json={
            "name": label or f"DEMOSTRACIÓN {track}", "kind": kind, "track": track, "section_id": section,
        }).json()

    pilot = cohort("demo", "pilot", sample["other_section"], "Piloto de demostración")
    experimental = cohort("demo", "experimental", sample["section"], "Experimento de demostración")
    pilots = f"{root}/cohorts/{pilot['id']}"
    experiments = f"{root}/cohorts/{experimental['id']}"
    proof = {"status": "verified", "reference": "FIC-ENSAYO-2026"}
    request(op, "POST", root + "/authorization", 201, json=proof)

    def put_person(path, entry):
        person = request(op, "POST", path + "/participants", 201, json={"user_id": entry["id"]}).json()
        pre = f"{path}/participants/{person['id']}"
        request(op, "POST", pre + "/state", 409, json={"state": "active", "reason": "verified"})
        for kind in ("representative", "assent"):
            request(op, "POST", f"{pre}/authorizations/{kind}", 201, json=proof)
        request(op, "POST", pre + "/state", json={"state": "active", "reason": "verified"})
        return person

    def instrument(kind, title, items):
        option = request(op, "POST", root + "/instruments", 201, json={"kind": kind, "name": title}).json()
        base = f"{root}/instruments/{option['id']}/versions"
        body = {"items": items, "instructions": VERSION_NOTE, "expert_scale": {
            "criteria": ["Pertinencia", "Claridad"], "minimum": 1, "maximum": 5,
        }}
        return base, body, request(op, "POST", base, 201, json=body).json()

    paar_base, definition, v1 = instrument("paar", "PAAR de demostración", PAAR_ITEMS)
    sus_base, sus_definition, sus_version = instrument("sus", "SUS de demostración", SUS_ITEMS)
    revision = request(op, "POST", paar_base, 201, json={
        **definition, "items": ["Antes de estudiar, escribo lo que quiero entender.", *PAAR_ITEMS[1:]],
    }).json()
    assert revision["number"] == 2
    vpath = root + "/versions/" + v1["id"]

    def version_state(path, state, status=200):
        return request(op, "POST", path + "/state", status, json={"state": state, "reference": "FIC-REVISION-01"}).json()

    def prepare(path, app_type, version, people, status=201, instructions=INSTRUCTIONS):
        return request(op, "POST", path + "/applications", status, json={
            "kind": app_type, "version_id": version, "instructions": instructions,
            "participant_ids": [item["id"] for item in people],
        }).json()

    def state(path, app, state):
        return request(op, "POST", f"{path}/applications/{app['id']}/state", json={
            "state": state, "reference": "FIC-ADMIN-2026",
        }).json()

    target("posttest", 409)
    target("preparation")
    target("validation", 409)
    published = version_state(vpath, "review")
    assert len(published["fingerprint"]) == 64
    request(op, "PUT", vpath, 409, json=definition)
    version_state(root + "/versions/" + sus_version["id"], "review")
    compared = version_state(root + "/versions/" + revision["id"], "review")
    assert compared["fingerprint"] != published["fingerprint"]
    target("validation")
    version_state(vpath, "experts")
    version_state(vpath, "pilot_ready", 409)
    for i in range(5):
        judge = request(op, "POST", vpath + "/experts", 201, json={"code": f"FIC-EXP-{i+1}"}).json()
        request(op, "PUT", vpath + "/experts/" + judge["id"], json={
            "ratings": {"Pertinencia": [5, 4, 5, 4, 3][i:i+1]*24,
                        "Claridad": [3+(n+i)%3 for n in range(24)]},
            "observations": "Observación sintética de prueba.",
        })
    judge_summary = request(op, "GET", vpath + "/experts").json()
    assert next(row for row in judge_summary["results"] if row["criterion"] == "Pertinencia")["v"] == .8
    version_state(vpath, "pilot_ready")
    target("pilot")
    use_exception = os.environ.get("AUSUBEL_RESEARCH_TEST_EXCEPTION") == "1"
    n_pilot = 25 if os.environ.get("AUSUBEL_RESEARCH_FULL_FIXTURE") == "1" else 3
    n_experiment = 30 if os.environ.get("AUSUBEL_RESEARCH_FULL_FIXTURE") == "1" else 3
    with ExitStack() as stack:
        groups = {}
        for path, count, section in [(pilots, n_pilot, sample["other_section"]), (experiments, n_experiment, sample["section"])]:
            accounts = []
            for i in range(count):
                # Optional local credential handoff for one synthetic student used in the browser.
                secret = token_urlsafe(24)
                entry, client = account_for(admin, sample["origin"], "student", stack, secret)
                request(admin, "POST", "academic/catalog/enrollments", 201, json={"student_id": entry["id"], "section_id": section})
                person = put_person(path, entry)
                accounts.append((entry, client, person, DemoCredentials(code=entry["code"], password=secret)))
            groups[path] = accounts
        a_p, a_e = groups[pilots], groups[experiments]
        e_p = [item[2] for item in a_e]
        p_p = [item[2] for item in a_p]
        first_e = a_e[0]
        request(op, "POST", pilots+"/participants", 409, json={"user_id": a_p[0][0]["id"]})
        request(op, "POST", experiments+"/participants", 422, json={"user_id": a_p[0][0]["id"]})
        prepare(pilots, "pilot", v1["id"], e_p, 409)
        voided = prepare(pilots, "demo", v1["id"], p_p)
        state(pilots, voided, "void")
        prepared = prepare(pilots, "demo", v1["id"], p_p)
        assert prepared["id"] != voided["id"]
        application = prepare(pilots, "pilot", v1["id"], p_p)
        state(pilots, application, "open")
        for i, (_, client, _, _) in enumerate(a_p):
            q = request(client, "GET", "research/questionnaires/" + application["id"]).json()
            send(client, q, mock_answers(i, "pilot", 24)[:8] if i == n_pilot-1 else mock_answers(i, "pilot", 24),
                 submit=i != n_pilot-1)
        state(pilots, application, "closed")
        incident = {"kind": "administration", "note": "Un registro parcial en el ensayo de administración."}
        request(op, "POST", pilots + f"/applications/{application['id']}/incidents", 201, json=incident)
        progress = request(op, "GET", pilots + f"/applications/{application['id']}/progress").json()
        assert progress["incidents"][0]["note"] == incident["note"]
        assert sum(row["status"] == "partial" for row in progress["assignments"]) == 1
        summary = request(op, "GET", pilots + "/pilot").json()
        assert summary["global"]["valid"] == n_pilot-1 and summary["global"]["incomplete"] == 1
        version_state(vpath, "piloted")
        version_state(vpath, "approved", 403)
        target("ready")
        target("pretest")
        pretest = prepare(experiments, "pretest", v1["id"], e_p)
        state(experiments, pretest, "open")
        path = "research/questionnaires/" + pretest["id"]
        q = request(first_e[1], "GET", path).json()
        assert all(item["value"] is None for item in q["items"])
        assert "grade" not in q and "score" not in q
        request(a_p[0][1], "GET", path, 404)
        request(sample["teacher"], "GET", path, 403)
        request(first_e[1], "POST", f"{PHASE_ROOT}/{uid()}/turns", 409, json={"request_id": uid(), "question": "Consulta sintética."})
        send(first_e[1], q, [1], status=422)
        for data in (
            {"version_id": revision["id"], "answers": []},
            {"version_id": q["version_id"], "answers": [{"item_id": uid(), "value": 1}]},
            {"version_id": q["version_id"], "answers": [{"item_id": q["items"][0]["id"], "value": 6}]},
            {"version_id": q["version_id"], "answers": [{"item_id": q["items"][0]["id"], "value": 2}]*2},
        ):
            request(first_e[1], "PUT", path, 422, json={**data, "request_id": uid(), "revision": 0})
        saved = send(first_e[1], q, [4, 2], submit=False)
        assert saved == request(first_e[1], "GET", path).json()
        if os.environ.get("AUSUBEL_RESEARCH_RESTART") == "1":
            from subprocess import run
            from httpx import TransportError
            run(["docker", "compose", "--profile", "demo", "restart", "backend"], check=True, capture_output=True)
            limit = monotonic() + 30
            while monotonic() < limit:
                try:
                    if first_e[1].get("/api/health/ready").is_success:
                        break
                except TransportError:
                    pass
                sleep(.5)
            assert saved == request(first_e[1], "GET", path).json()
        for i, (_, client, _, _) in enumerate(a_e):
            q = request(client, "GET", path).json()
            key = uid()
            fs = send(client, q, mock_answers(i, "pretest", 24), request_id=key)
            assert fs == send(client, q, mock_answers(i, "pretest", 24), request_id=key)
            assert fs["submitted_at"]
        state(experiments, pretest, "closed")
        state(experiments, pretest, "closed")
        request(first_e[1], "PUT", path, 409, json={"version_id": v1["id"], "request_id": uid(), "revision": 2, "answers": []})
        target("intervention")
        target("posttest", 409)
        exception = {"reference": "FIC-EXCEPCION", "reason": "calendar_cancelled"}
        request(op, "POST", root + "/intervention-exception", 409, json=exception)
        for i, slot in enumerate(calendar):
            if use_exception and i == len(calendar)-1:
                request(op, "PUT", f"study/programs/{program_id}/slots/{i+1}/state", json={"status": "cancelled"})
                continue
            request(op, "PUT", f"study/programs/{program_id}/slots/{i+1}/state", json={"status": "held"})
            for index, (entry, _, _, _) in enumerate(a_e[:min(6, n_experiment)]):
                if i < (12, 9, 10, 12, 5, 10)[index]:
                    request(sample["teacher"], "PUT", f"study/teacher/slots/{slot['id']}/attendance/{entry['id']}", json={
                        "revision": 0, "status": "present", "text": "Asistencia simulada para ensayar la matriz.",
                    })
        if use_exception:
            target("posttest", 409)
            request(op, "POST", root + "/intervention-exception", 201, json=exception)
        target("posttest")
        prepare(experiments, "posttest", revision["id"], e_p, 409)
        prepare(experiments, "posttest", v1["id"], e_p, 409, instructions="Instrucciones diferentes.")
        posttest = prepare(experiments, "posttest", v1["id"], e_p)
        prepare(experiments, "sus", sus_version["id"], e_p, 409)
        state(experiments, posttest, "open")
        for i, (_, client, _, _) in enumerate(a_e):
            q = request(client, "GET", "research/questionnaires/" + posttest["id"]).json()
            assert all(item["value"] is None for item in q["items"])
            values = mock_answers(i, "posttest", 24)
            send(client, q, values[:4] if i == n_experiment-1 else values, submit=i != n_experiment-1)
        state(experiments, posttest, "closed")
        sus_app = prepare(experiments, "sus", sus_version["id"], e_p)
        state(experiments, sus_app, "open")
        for i, (_, client, _, _) in enumerate(a_e):
            q = request(client, "GET", "research/questionnaires/" + sus_app["id"]).json()
            send(client, q, mock_answers(i, "sus", 10))
        state(experiments, sus_app, "closed")
        values = request(op, "GET", experiments + f"/applications/{sus_app['id']}/progress").json()["sus"]
        assert values["valid"] == n_experiment and values["mean"] is not None
        assert values["meets_target"] == (values["mean"] > 68)
        target("closed")
        yield {"study": study, "root": root, "pilots": pilots, "exp": experiments, "pilot": pilot, "experimental": experimental,
               "sample": sample, "version": v1, "v2": revision, "judges": judge_summary, "reliability": summary,
               "people": a_e, "pretest": pretest, "posttest": posttest, "sus": sus_app, "program": program_id,
               "n_pilot": n_pilot, "n_experiment": n_experiment, "use_exception": use_exception}


def archive(name, body):
    folder = os.environ.get("AUSUBEL_RESEARCH_EVIDENCE")
    if not folder:
        return
    output = Path(folder)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    (output / name).write_text(body, encoding="utf-8")


def test_ci08_to_ci12_protocol_pilot_permissions_and_exports(science):
    op, p = science["sample"]["researcher"], science
    detail = request(op, "GET", p["root"]).json()
    assert detail["state"] == "closed"
    assert detail["synthetic"] is True
    status = request(op, "GET", p["exp"] + "/matrix").json()
    indexed_rows = {row["participant_id"]: row for row in status}
    eligible, insufficient, incomplete = (indexed_rows[row[2]["id"]] for row in (p["people"][0], p["people"][1], p["people"][-1]))
    assert eligible["eligible"] and eligible["attendance"] == (11 if p["use_exception"] else 12)
    assert insufficient["reason"] == "insufficient_attendance" and insufficient["paired_complete"]
    assert incomplete["reason"] == "missing_pair" and incomplete["posttest"] == "partial"

    request(op, "POST", p["exp"] + "/matrix/" + insufficient["participant_id"], 409, json={
        "included": True, "reason": "criteria_met",
    })
    for row, included, reason in [(eligible, True, "criteria_met"), (insufficient, False, "insufficient_attendance")]:
        request(op, "POST", p["exp"] + "/matrix/" + row["participant_id"], 201, json={"included": included, "reason": reason})

    for code, verdict in [("CP-01", "passed"), ("CP-18", "partial")]:
        request(op, "POST", p["root"] + "/technical/cases", 201, json={
            "code": code, "status": verdict, "evidence": "EVIDENCIA-DEMO-FUNCIONAL", "release": "ensayo-v1",
        })
    request(op, "POST", p["root"] + "/technical/cases", 422, json={
        "code": "CI-01", "status": "passed", "evidence": "EVIDENCIA-LOCAL", "release": "ensayo-v1",
    })
    for thermal, state, milliseconds in (("warm", "valid", 1700), ("cold", "valid", 3500), ("warm", "rejected", None)):
        request(op, "POST", p["root"] + "/technical/latencies", 201, json={
            "status": state, "elapsed_ms": milliseconds, "evidence": "MUESTRA-FICTICIA",
            "thermal": thermal, "load": "sequential", "release": "ensayo-v1",
        })
    tests = request(op, "GET", p["root"] + "/technical").json()
    assert tests["validated"] == 1 and tests["planned"] == 18
    assert any(entry["mean_valid_ms"] == 3500 for entry in tests["latencies"])

    for name in ("participants", "experts", "pilot", "pretest", "posttest", "sus", "indicators", "dimensions", "global",
                 "attendance", "technical", "latencies", "pairs"):
        data = {"dataset": name, "purpose": "ENSAYO-EXPORTACION-FICTICIO", "version_id": p["version"]["id"]}
        path = p["pilots"] if name == "pilot" else p["exp"]
        response = request(op, "POST", path + "/exports", json=data)
        assert response.headers["Cache-Control"] == "no-store"
        records = list(csv.DictReader(StringIO(response.text)))
        assert records and all(line["marca"] == "DEMOSTRACIÓN" for line in records)
        assert all("password" not in line and "user_id" not in line for line in records)
        if name == "pairs":
            data_by_code = {entry["participante_codigo"]: entry for entry in records}
            row = data_by_code[eligible["code"]]
            assert int(row["paar_pre"]) == sum(mock_answers(0, "pretest", 24))
            assert row["elegible_analisis"] == "1" and int(row["nfme_pre"]) == sum(mock_answers(0, "pretest", 24)[:4])
            assert "sus" not in row
            assert incomplete["code"] not in data_by_code
        archive(f"{name}.csv", response.text)
    request(op, "POST", p["exp"] + "/exports", 422, json={"dataset": "pilot", "purpose": "ENSAYO-EXPORTACION-FICTICIO"})
    request(p["sample"]["admin"], "POST", p["exp"] + "/exports", 403, json={"dataset": "pairs", "purpose": "ENSAYO-EXPORTACION-FICTICIO"})
    with ExitStack() as stack:
        entry, researcher = account_for(p["sample"]["admin"], p["sample"]["origin"], "researcher", stack)
        request(researcher, "GET", p["root"], 404)
        request(op, "PUT", p["root"] + "/access", json={"user_id": entry["id"], "manage": True})
        request(researcher, "GET", p["root"])
        request(researcher, "GET", p["exp"] + "/matrix", 404)
        request(researcher, "POST", p["exp"] + "/exports", 404, json={"dataset": "pairs", "purpose": "ENSAYO-EXPORTACION-FICTICIO"})
        request(op, "PUT", p["root"] + "/access", json={"user_id": entry["id"], "manage": True,
            "responses": True, "export": True, "cohort_ids": [p["experimental"]["id"]]})
        limited = request(researcher, "GET", p["root"]).json()
        assert [group["id"] for group in limited["cohorts"]] == [p["experimental"]["id"]]
        request(researcher, "GET", p["exp"] + "/matrix")
        request(researcher, "GET", p["pilots"] + "/pilot", 404)
        request(researcher, "POST", p["pilots"] + "/exports", 404, json={"dataset": "pilot", "purpose": "ENSAYO-EXPORTACION-FICTICIO"})
    audits = request(op, "GET", p["root"] + "/audit").json()
    assert "dataset_exported" in {row["action"] for row in audits}
    if p["use_exception"]:
        recorded = next(row for row in audits if row["action"] == "intervention_exception")
        assert recorded["details"]["cancelled_slots"] == [12]
    archived = {"seed": SEED, "study": detail, "judgment": p["judges"], "pilot": p["reliability"],
                "matrix": status, "technical": tests, "audit": audits}
    archive("escenario.json", json.dumps(archived, ensure_ascii=False, indent=2))


def test_ci13_real_gate_withdrawal_and_resource_isolation(science):
    p = science
    op = p["sample"]["researcher"]
    previous = p["people"][1]
    person = previous[2]
    path = f"{p['exp']}/participants/{person['id']}"
    request(op, "POST", path + "/state", json={"state": "withdrawn", "reason": "participant_request"})
    request(previous[1], "GET", f"research/questionnaires/{p['pretest']['id']}", 404)
    exported = request(op, "POST", p["exp"] + "/exports", json={"dataset": "pairs", "purpose": "ENSAYO-RETIRO"}).text
    assert person["code"] not in exported
    snapshot = request(op, "GET", p["exp"] + "/matrix").json()
    assert next(row for row in snapshot if row["code"] == person["code"])["reason"] == "withdrawn"
    request(op, "GET", f"{p['root']}/cohorts/{uid()}/matrix", 404)
    planned = request(op, "POST", "research/studies", 201, json={
        "title": "Protocolo pendiente " + p["sample"]["mark"], "description": "Preparación sin datos.", "synthetic": False,
    }).json()
    root = "research/studies/" + planned["id"]
    cohort = request(op, "POST", root + "/cohorts", 201, json={"name": "Piloto previsto", "kind": "pilot", "track": "pilot"}).json()
    request(op, "POST", root + f"/cohorts/{cohort['id']}/participants", 403, json={})
    request(op, "POST", root + f"/cohorts/{cohort['id']}/exports", 403, json={"dataset": "participants", "purpose": "ENSAYO-BLOQUEADO"})

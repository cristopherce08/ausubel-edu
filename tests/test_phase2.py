from contextlib import ExitStack
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
from time import monotonic, sleep
from uuid import uuid4
from zipfile import ZipFile

import httpx
import pytest

from conftest import DemoCredentials, ROOT
from synthetic_documents import SOIL, WATER, docx, pdf


def request(client, method, path, status=200, **kwargs):
    response = client.request(method, f"/api/{path}", **kwargs)
    assert response.status_code == status, f"{method} {path} esperaba {status}, recibió {response.status_code}"
    return response


def client_for(origin):
    cert = ssl.create_default_context(cafile=str(ROOT / ".local/tls/localhost.crt")) if origin.startswith("https:") else True
    return httpx.Client(
        base_url=origin, verify=cert, headers={"Origin": origin}, trust_env=False, timeout=50,
    )


def evidence(name, data):
    directory = os.environ.get("AUSUBEL_PHASE2_EVIDENCE")
    if directory:
        dest = Path(directory)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


@pytest.fixture(scope="module")
def sample(origin, accounts):
    with ExitStack() as stack:
        users = {role: stack.enter_context(client_for(origin)) for role in accounts}
        for role, client in users.items():
            request(client, "POST", "auth/login", json=accounts[role])
        admin = users["admin"]
        grade = next(item["id"] for item in request(admin, "GET", "academic/catalog/grades").json()
                     if item["values"]["ordinal"] == 4)
        another_grade = next(item["id"] for item in request(admin, "GET", "academic/catalog/grades").json()
                             if item["values"]["ordinal"] == 3)
        accounts_db = {item["code"]: item for item in request(admin, "GET", "academic/accounts").json()}
        mark = f"DEMO-{uuid4().hex[:6].upper()}"

        def create(kind, **values):
            return request(admin, "POST", f"academic/catalog/{kind}", 201, json=values).json()["id"]

        today = date.today()
        period = create("periods", name=f"Periodo {mark}", starts_on=(today - timedelta(days=90)).isoformat(),
                        ends_on=(today + timedelta(days=90)).isoformat())
        subject = create("subjects", name=f"Ciencia y ambiente {mark}")
        section = create("sections", name=f"Sección A {mark}", period_id=period, grade_id=grade)
        other_section = create("sections", name=f"Sección B {mark}", period_id=period, grade_id=grade)
        unrelated_section = create("sections", name=f"Otro grado {mark}", period_id=period, grade_id=another_grade)
        context = create("curricula", grade_id=grade, subject_id=subject)
        offering = create("offerings", section_id=section, grade_subject_id=context)
        request(admin, "POST", "academic/catalog/offerings", 409,
                json={"section_id": unrelated_section, "grade_subject_id": context})
        unit = create("units", grade_subject_id=context, name="Agua y ecosistemas")
        topic = create("topics", unit_id=unit, name="El ciclo del agua")
        soil_topic = create("topics", unit_id=unit, name="Agua y suelos")
        hidden_unit = create("units", grade_subject_id=context, name="Contexto excluido")
        request(admin, "POST", "academic/catalog/units", 409,
                json={"grade_subject_id": context, "name": "Agua y ecosistemas"})
        create("teaching", teacher_id=accounts_db[accounts["teacher"]["code"]]["id"], offering_id=offering)
        create("enrollments", student_id=accounts_db[accounts["student"]["code"]]["id"], section_id=section)

        secret = secrets.token_urlsafe(24)
        second = request(admin, "POST", "academic/accounts", 201, json={"role": "student", "password": secret}).json()
        assert "password" not in second and second["code"].startswith("EST-")
        other = stack.enter_context(client_for(origin))
        request(other, "POST", "auth/login", json=DemoCredentials(code=second["code"], password=secret))
        create("enrollments", student_id=second["id"], section_id=section)

        result = dict(
            **users, origin=origin, mark=mark, grade=grade, section=section, other_section=other_section, context=context,
            offering=offering, unit=unit, topic=topic, soil_topic=soil_topic, hidden_unit=hidden_unit,
            other=other, other_id=second["id"], student_code=accounts["student"]["code"],
        )
        yield result


def goal_data(sample):
    return {
        "title": f"Explicar el ciclo del agua {sample['mark']}", "description": "Plan de estudio de demostración.",
        "offering_id": sample["offering"], "unit_id": sample["unit"], "topic_id": sample["topic"],
        "scheduled_at": (datetime.now(UTC) + timedelta(minutes=45)).isoformat(), "duration_minutes": 25,
        "strategy": "Hacer un esquema", "resources": "Ficha y cuaderno", "criterion": "Explico tres cambios de estado",
        "subgoals": [{"title": "Leer la ficha"}, {"title": "Dibujar el esquema"}],
    }


def upload(sample, title, content, extension="pdf", topic=None, unit=None, status=201, document=None):
    mime = "application/pdf" if extension == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    fields = {
        "grade_subject_id": sample["context"], "unit_id": unit or sample["unit"], "title": title,
        "description": "Material sintético original · DEMOSTRACIÓN", "provenance": "Equipo de demostración",
    }
    if topic:
        fields["topic_id"] = topic
    if document:
        fields["document_id"] = document
    return request(
        sample["teacher"], "POST", "library/upload", status, data=fields, files={"file": (f"demostracion.{extension}", content, mime)},
    ).json()


def await_version(sample, version, technical, timeout=40):
    status = None
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        status = request(sample["teacher"], "GET", f"library/versions/{version}").json()
        if status["technical"] == technical:
            return status
        if status["technical"] == "error" and technical != "error":
            pytest.fail(f"Error de procesamiento {status['error']}", pytrace=False)
        sleep(.5)
    pytest.fail(f"Se esperaba estado {technical}, último estado {status and status['technical']}", pytrace=False)


def search(sample, query="¿Cómo se evaporan y condensan el agua y el vapor para formar nubes?", topic=None, unit=None):
    return request(sample["researcher"], "POST", "rag/search", json={
        "grade_subject_id": sample["context"], "unit_id": unit or sample["unit"], "topic_id": topic, "query": query,
    }).json()


def scoped(sample):
    return {"grade_subject_id": sample["context"], "unit_id": sample["unit"], "topic_id": sample["topic"]}


@pytest.fixture(scope="module")
def indexed(sample):
    content = pdf(f"DEMOSTRACIÓN · {sample['mark']}", WATER)
    primary = upload(sample, f"DEMOSTRACIÓN · Ciclo del agua {sample['mark']}", content, topic=sample["topic"])
    key = primary["version_id"]
    await_version(sample, key, "extracted")
    extracted = request(sample["teacher"], "GET", f"library/versions/{key}/text").json()
    assert any(block["reference"] == "p. 1" and "evaporación" in block["text"] for block in extracted)
    request(sample["teacher"], "POST", f"library/versions/{key}/approve")
    processed = await_version(sample, key, "indexed")
    return processed, content


def test_cp01_pseudonymous_login_and_scope(sample):
    path = "academic/courses"
    session = request(sample["student"], "GET", "auth/me").json()
    assert session == {"code": sample["student_code"], "role": "student", "is_demo": True}
    assert request(sample["student"], "GET", "workspaces/student").json()["code"] == sample["student_code"]
    assert sample["offering"] in {item["offering_id"] for item in request(sample["student"], "GET", path).json()}
    request(sample["student"], "GET", "academic/accounts", 403)
    roster = request(sample["teacher"], "GET", f"academic/sections/{sample['section']}/roster").json()
    assert sample["student_code"] in roster["students"]
    request(sample["teacher"], "GET", f"academic/sections/{sample['other_section']}/roster", 404)


def test_cp02_create_complete_goal_and_persist(sample):
    draft = goal_data(sample)
    created = request(sample["student"], "POST", "planning/goals", 201, json=draft).json()
    assert len(created["subgoals"]) == 2 and created["revision"] == 1
    assert request(sample["student"], "GET", f"planning/goals/{created['id']}").json() == created
    assert created["id"] in {item["id"] for item in request(sample["student"], "GET", "planning/goals", params={
        "offering_id": draft["offering_id"], "status": "pending",
    }).json()}
    request(sample["student"], "POST", "planning/goals", 422, json={**draft, "subgoals": []})
    evidence("cp02-meta", {key: created[key] for key in ("id", "title", "offering_id", "scheduled_at", "revision")})


def test_cp03_edit_reschedule_and_isolate_peers(sample):
    draft = goal_data(sample)
    first = request(sample["student"], "POST", "planning/goals", 201, json=draft).json()
    path = f"planning/goals/{first['id']}"
    update = {
        **draft, "title": "DEMOSTRACIÓN · Meta reprogramada", "status": "in_progress", "revision": 1,
        "scheduled_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        "subgoals": [{**first["subgoals"][1], "done": True}, first["subgoals"][0]],
    }
    latest = request(sample["student"], "PUT", path, json=update).json()
    assert latest["revision"] == 2 and latest["subgoals"][0]["id"] == first["subgoals"][1]["id"]
    assert [item["revision"] for item in request(sample["student"], "GET", f"{path}/history").json()] == [2, 1]
    request(sample["student"], "PUT", path, 409, json=update)
    request(sample["other"], "GET", path, 404)
    request(sample["other"], "GET", f"{path}/history", 404)
    request(sample["other"], "PUT", path, 404, json={**update, "revision": 2})


def test_cp04_validate_approve_and_index_pdf_and_docx(sample, indexed):
    primary, content = indexed
    assert primary["approval"] == "approved" and primary["fragment_count"] > 0
    assert request(sample["student"], "GET", f"library/versions/{primary['version_id']}/file").content == content
    upload(sample, "Duplicado", content, status=409)
    upload(sample, "Firma inválida", b"contenido incorrecto", status=422)
    good = docx(f"DEMOSTRACIÓN · {sample['mark']}", SOIL)
    buffer = BytesIO()
    with ZipFile(BytesIO(good)) as source, ZipFile(buffer, "w") as edited:
        for item in source.infolist():
            edited.writestr(item, source.read(item))
        edited.writestr("word/vbaProject.bin", b"marcador de prueba")
    upload(sample, "Macro rechazada", buffer.getvalue(), "docx", status=422)
    scanned = upload(sample, f"DEMOSTRACIÓN · Sin texto {sample['mark']}", pdf("", "", sample["mark"]))
    assert await_version(sample, scanned["version_id"], "error")["error"] == "requires_ocr"
    alternate = upload(sample, f"DEMOSTRACIÓN · Suelos {sample['mark']}", good, "docx", topic=sample["soil_topic"])
    key = alternate["version_id"]
    await_version(sample, key, "extracted")
    text = request(sample["teacher"], "GET", f"library/versions/{key}/text").json()
    assert all(item["reference"].startswith("bloque ") for item in text)
    request(sample["teacher"], "POST", f"library/versions/{key}/approve")
    alternate = await_version(sample, key, "indexed")
    measures = ("version_id", "extraction_ms", "embedding_ms", "indexing_ms", "fragment_count", "model_state")
    evidence("cp04-indexacion", [{key: item[key] for key in measures} for item in (primary, alternate)])
    sample["alternate"] = alternate


def test_cp05_retrieve_real_source_and_measure(sample, indexed):
    primary, _content = indexed
    if os.environ.get("AUSUBEL_MEASURE_COLD") == "1":
        subprocess.run(
            ["ollama", "stop", "bge-m3:latest"], check=True, capture_output=True,
            env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"}, timeout=12,
        )
    measurements = [search(sample, topic=sample["topic"]) for _ in range(4)]
    for result in measurements:
        assert result["status"] == "evidence"
        first = result["results"][0]
        assert first["document_id"] == primary["document_id"] and first["reference"] == "p. 1"
        assert first["version"] == 1 and first["score"] >= result["threshold"]
        assert "condensa" in first["fragment"]
    assert search(sample, query="¿Cómo se compone una fuga musical para clavecín barroco?", topic=sample["topic"])["status"] == "insufficient_knowledge"
    evidence("cp05-busqueda", measurements)


def test_cp06_exclude_pending_archived_scope_and_other_environment(sample, indexed):
    primary, _content = indexed
    article = upload(sample, f"DEMOSTRACIÓN · Pendiente {sample['mark']}", docx(sample["mark"], SOIL), "docx", topic=sample["soil_topic"])
    await_version(sample, article["version_id"], "extracted")
    request(sample["student"], "GET", f"library/versions/{article['version_id']}/file", 404)
    request(sample["student"], "POST", "rag/search", 403, json={**scoped(sample), "query": "ciclo del agua"})
    assert search(sample, unit=sample["hidden_unit"])["status"] == "insufficient_knowledge"

    alternate = sample.get("alternate")
    if alternate is None:
        alternate = upload(sample, sample["mark"], docx(sample["mark"] + " archivo", SOIL), "docx", topic=sample["soil_topic"])
        await_version(sample, alternate["version_id"], "extracted")
        request(sample["teacher"], "POST", f"library/versions/{alternate['version_id']}/approve")
        await_version(sample, alternate["version_id"], "indexed")
    key = alternate["version_id"]
    assert search(sample, query="Infiltración en arena y poros del suelo", topic=sample["soil_topic"])["status"] == "evidence"
    request(sample["teacher"], "POST", f"library/versions/{key}/archive")
    assert search(sample, query="Infiltración en arena y poros del suelo", topic=sample["soil_topic"])["status"] == "insufficient_knowledge"
    await_version(sample, key, "removed")

    other_tls = sample["origin"].startswith("http:")
    other_origin = "https://localhost:4443" if other_tls else "http://localhost:4280"
    filename = "institutional-credentials.json" if other_tls else "demo-credentials.json"
    with client_for(other_origin) as isolated:
        secrets_path = ROOT / ".local" / filename
        operator = next(item for item in json.loads(secrets_path.read_text()) if item["role"] == "researcher")
        credential = DemoCredentials(code=operator["code"], password=operator["password"])
        request(isolated, "POST", "auth/login", json=credential)
        request(isolated, "GET", f"library/versions/{primary['version_id']}/file", 404)
        request(isolated, "POST", "rag/search", 404, json={**scoped(sample), "query": "evaporación y nubes"})
    evidence("cp06-aislamiento", {"archivo": key, "resultado_retirado": "insufficient_knowledge", "cruce": 404})


def test_account_reset_revokes_sessions_and_role_is_scoped(sample):
    fresh = secrets.token_urlsafe(24)
    view = request(sample["admin"], "PUT", f"academic/accounts/{sample['other_id']}/password", json={"password": fresh}).json()
    assert "password" not in view
    request(sample["other"], "GET", "auth/me", 401)
    request(sample["other"], "POST", "auth/login", json=DemoCredentials(code=view["code"], password=fresh))
    request(sample["admin"], "PUT", f"academic/accounts/{sample['other_id']}", 409, json={"role": "teacher"})
    request(sample["admin"], "PUT", f"academic/accounts/{sample['other_id']}", json={"role": "student", "active": False})
    request(sample["other"], "GET", "auth/me", 401)


@pytest.mark.skipif(os.environ.get("AUSUBEL_TEST_DOCKER") != "1", reason="Prueba operativa explícita del perfil demo")
def test_reindex_recovers_from_qdrant_failure_and_restart(sample, indexed):
    assert sample["origin"] == "http://localhost:4280"
    main, _content = indexed
    key = main["version_id"]
    command = ["docker", "compose", "--profile", "demo"]

    def compose(*args):
        subprocess.run([*command, *args], check=True, capture_output=True, cwd=ROOT, timeout=45)

    compose("stop", "qdrant")
    try:
        request(sample["teacher"], "POST", f"library/versions/{key}/reindex")
        failed = await_version(sample, key, "error", timeout=35)
        assert failed["attempts"] == 3
    finally:
        compose("up", "-d", "--wait", "qdrant")
    request(sample["teacher"], "POST", f"library/versions/{key}/retry")
    await_version(sample, key, "indexed")
    compose("restart", "backend", "worker")
    deadline = monotonic() + 35
    while monotonic() < deadline:
        try:
            if sample["researcher"].get("/api/health/ready").status_code == 200:
                break
        except httpx.HTTPError:
            pass
        sleep(1)
    assert search(sample, topic=sample["topic"])["results"][0]["document_id"] == main["document_id"]
    assert request(sample["student"], "GET", f"library/versions/{key}/file").status_code == 200
    evidence("recuperacion", {"intentos_agotados": failed["attempts"], "error": failed["error"], "reintento": "indexed", "persistencia": True})


def test_approved_new_version_replaces_previous_index(sample, indexed):
    primary, _content = indexed
    updated = pdf(f"DEMOSTRACIÓN · Revisión {sample['mark']}", WATER + " La energía solar impulsa el ciclo.")
    revised = upload(sample, primary["title"], updated, topic=sample["topic"], document=primary["document_id"])
    assert revised["version"] == 2
    key = revised["version_id"]
    await_version(sample, key, "extracted")
    request(sample["teacher"], "POST", f"library/versions/{key}/approve")
    await_version(sample, key, "indexed")
    await_version(sample, primary["version_id"], "removed")
    assert {item["version"] for item in search(sample, topic=sample["topic"])["results"]} == {2}

"""Auditoría de seguridad de entorno HTTP/HTTPS: cabeceras, CSRF, puertos, aislamiento y carga segura."""
import secrets
import socket
import ssl

import httpx

from conftest import DemoCredentials, ROOT
from test_phase2 import client_for, indexed, request, sample, scoped, upload
from test_phase3 import turn

ORIGIN = "http://localhost:4280"
HTTPS_ORIGIN = "https://localhost:4443"


def tls_ca():
    return ssl.create_default_context(cafile=str(ROOT / ".local/tls/localhost.crt"))


def api(path: str) -> str:
    return f"/api/{path}"


def test_http_and_https_security_headers_isolation_and_csrf():
    # Puertos internos de base de datos y vectores nunca expuestos en localhost
    for port in (5432, 6333):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            assert sock.connect_ex(("127.0.0.1", port)) != 0

    for base_url, verify in ((ORIGIN, True), (HTTPS_ORIGIN, tls_ca())):
        with httpx.Client(base_url=base_url, verify=verify, trust_env=False, timeout=15) as anon:
            home = anon.get("/")
            assert home.status_code == 200
            headers = {k.lower(): v for k, v in home.headers.items()}
            assert headers.get("x-content-type-options") == "nosniff"
            assert headers.get("referrer-policy") == "no-referrer"
            assert headers.get("permissions-policy") == "camera=(), microphone=(), geolocation=()"
            assert "frame-ancestors 'none'" in headers.get("content-security-policy", "")
            assert headers.get("server") == "nginx"
            assert anon.get("/api/academic/accounts").status_code == 401
            assert anon.get("/api/research/studies").status_code == 401
            evil = anon.post("/api/auth/logout", headers={"Origin": "https://atacante.invalid"})
            assert evil.status_code == 403


def test_cross_student_cross_teacher_cross_study_and_upload_security(sample, indexed):
    other_pw = secrets.token_urlsafe(22)
    other = request(sample["admin"], "POST", "academic/accounts", 201, json={"password": other_pw, "role": "student"}).json()
    owner_pw = secrets.token_urlsafe(22)
    owner = request(sample["admin"], "POST", "academic/accounts", 201, json={"password": owner_pw, "role": "student"}).json()
    request(sample["admin"], "POST", "academic/catalog/enrollments", 201, json={"student_id": owner["id"], "section_id": sample["section"]})
    other_t_pw = secrets.token_urlsafe(22)
    other_teacher = request(sample["admin"], "POST", "academic/accounts", 201, json={"password": other_t_pw, "role": "teacher"}).json()
    other_r_pw = secrets.token_urlsafe(22)
    other_researcher = request(sample["admin"], "POST", "academic/accounts", 201, json={"password": other_r_pw, "role": "researcher"}).json()

    from test_phase2 import goal_data
    with client_for(sample["origin"]) as owner_client:
        request(owner_client, "POST", "auth/login", json=DemoCredentials(code=owner["code"], password=owner_pw))
        goal = request(owner_client, "POST", "planning/goals", 201, json=goal_data(sample)).json()
        started = request(owner_client, "POST", "study/sessions", 201, json={"goal_id": goal["id"], "mode": "demo", "request_id": str(__import__("uuid").uuid4())}).json()
        sid = started["id"]
        request(owner_client, "POST", f"study/sessions/{sid}/actions", 200, json={"action": "start", "request_id": str(__import__("uuid").uuid4())})
        request(owner_client, "POST", f"study/sessions/{sid}/actions", 200, json={"action": "execute", "confirmed": True, "request_id": str(__import__("uuid").uuid4())})
        reply, _ = turn(owner_client, f"study/sessions/{sid}/turns", "¿Cómo se condensan las gotas para formar nubes?")
        assert reply["status"] == "ready" and reply["knowledge"] == "sufficient"
        request(owner_client, "POST", f"study/sessions/{sid}/actions", 200, json={"action": "finish", "request_id": str(__import__("uuid").uuid4())})

    with client_for(sample["origin"]) as intruder:
        request(intruder, "POST", "auth/login", json=DemoCredentials(code=other["code"], password=other_pw))
        assert intruder.get(api(f"study/sessions/{sid}")).status_code == 404
        assert intruder.get(api(f"study/sessions/{sid}/turns")).status_code == 404
        assert intruder.get(api("research/studies")).status_code == 403

    with client_for(sample["origin"]) as other_doc:
        request(other_doc, "POST", "auth/login", json=DemoCredentials(code=other_teacher["code"], password=other_t_pw))
        assert other_doc.get(api(f"study/teacher/sections/{sample['section']}/sessions")).status_code == 404

    with client_for(sample["origin"]) as other_inv:
        request(other_inv, "POST", "auth/login", json=DemoCredentials(code=other_researcher["code"], password=other_r_pw))
        for st in sample["researcher"].get(api("research/studies")).json():
            assert other_inv.get(api(f"research/studies/{st['id']}")).status_code == 404
        assert other_inv.get(api("research/studies")).json() == []

    # Rechazo de contenido activo en carga documental
    upload(
        sample, "Prueba inválida",
        b"%PDF-1.4\n1 0 obj << /JS (alert(1)) >> endobj\n%%EOF",
        topic=sample["topic"], status=422,
    )

    vid = indexed[0]["version_id"]
    dl = sample["student"].get(api(f"library/versions/{vid}/file"))
    assert dl.status_code == 200
    assert "no-store" in dl.headers.get("cache-control", "").lower()

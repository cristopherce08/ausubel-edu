from uuid import uuid4

import pytest


ROLES = ("student", "teacher", "researcher", "admin")


def test_openapi_and_health(client):
    assert client.get("/api/health/live").json() == {"status": "alive"}
    ready = client.get("/api/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"ready": True}
    openapi = client.get("/api/openapi.json").json()
    assert openapi["paths"]["/api/health/services"]["get"]["security"]
    assert "/api/auth/login" in openapi["paths"]


@pytest.mark.parametrize("path", ("/api/auth/me", "/api/workspaces/student", "/api/health/services"))
def test_protected_endpoints_require_a_session(client, path):
    assert client.get(path).status_code == 401


@pytest.mark.parametrize("role", ROLES)
def test_every_role_is_scoped_by_backend_permissions(client, origin, accounts, role):
    login = client.post("/api/auth/login", headers={"Origin": origin}, json=accounts[role])
    assert login.status_code == 200
    expected = {"role": role, "code": accounts[role]["code"], "is_demo": True}
    assert login.json() == expected
    assert client.get("/api/auth/me").json() == expected
    for workspace in ROLES:
        authorized = client.get(f"/api/workspaces/{workspace}")
        assert authorized.status_code == (200 if workspace == role else 403)
    services = client.get("/api/health/services")
    assert services.status_code == (200 if role == "admin" else 403)
    if role == "admin":
        assert set(services.json()) == {"postgres", "qdrant", "ollama", "models"}
        for status in services.json().values():
            assert status["available"]
            assert status["latency_ms"] >= 0


def test_origin_cookie_and_logout_revocation(client, origin, accounts):
    assert client.post("/api/auth/login", json=accounts["student"]).status_code == 403
    assert client.post("/api/auth/login", headers={"Origin": "http://127.0.0.1:7201"}, json=accounts["student"]).status_code == 403
    headers = {"Origin": origin}
    response = client.post("/api/auth/login", headers=headers, json=accounts["student"])
    assert response.status_code == 200
    secure = origin.startswith("https:")
    name = "__Host-ausubel_session" if secure else "ausubel_session"
    token = response.cookies[name]
    flags = response.headers["set-cookie"].lower()
    assert "httponly" in flags and "samesite=strict" in flags and "path=/" in flags
    assert ("; secure" in flags) == secure
    assert "domain=" not in flags
    assert response.headers["cache-control"] == "no-store"
    assert client.post("/api/auth/logout", headers={"Origin": "http://127.0.0.1:7201"}).status_code == 403
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers={"Cookie": f"{name}={token}"}).status_code == 401


def test_invalid_credentials_and_payload_do_not_echo_secrets(client, origin):
    headers = {"Origin": origin}
    code = f"UNKNOWN-{uuid4().hex[:12]}"
    password = f"example-{uuid4()}"
    rejected = client.post("/api/auth/login", headers=headers, json={"code": code, "password": password})
    assert rejected.status_code == 401
    assert password not in rejected.text
    assert code not in rejected.text
    invalid = client.post("/api/auth/login", headers=headers, json={"code": code, "password": password * 4})
    assert invalid.status_code == 422
    assert password not in invalid.text


def test_repeated_login_is_throttled(client, origin):
    headers = {"Origin": origin}
    payload = {"code": f"UNKNOWN-{uuid4().hex[:16]}", "password": "intento de prueba"}
    for _ in range(8):
        assert client.post("/api/auth/login", headers=headers, json=payload).status_code == 401
    assert client.post("/api/auth/login", headers=headers, json=payload).status_code == 429


def test_valid_logins_do_not_exhaust_the_per_code_limit(client, origin, accounts):
    for _ in range(9):
        assert client.post("/api/auth/login", headers={"Origin": origin}, json=accounts["teacher"]).status_code == 200

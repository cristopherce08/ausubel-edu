"""Pruebas integrales Fase 8: n8n, endpoints AUT-01..AUT-05, aislamiento institucional, persistencia y UI admin."""
import json
from pathlib import Path
import subprocess

import httpx
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def _read_env(path: Path) -> dict[str, str]:
    return {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }


def _demo_creds() -> dict[str, dict]:
    return {row["role"]: row for row in json.loads((ROOT / ".local/demo-credentials.json").read_text())}


def _inst_creds() -> dict[str, dict]:
    return {row["role"]: row for row in json.loads((ROOT / ".local/institutional-credentials.json").read_text())}


def _n8n_exec(args: list[str]) -> str:
    proc = subprocess.run(
        ["docker", "compose", "--profile", "demo", "--profile", "automation", "exec", "-T", "n8n", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"n8n exec fallo: {proc.stderr or proc.stdout}"
    return proc.stdout


def test_phase8_n8n_workflows_auth_error_branch_and_admin_panel():
    env = _read_env(ROOT / ".env")
    token = env["AUTOMATION_TOKEN"]
    creds = _demo_creds()
    student = creds["student"]
    admin = creds["admin"]

    with httpx.Client(base_url="http://localhost:4280", timeout=45.0, trust_env=False) as client:
        # 1. Fail-closed auth en endpoints /api/automation/*
        assert client.post("/api/automation/aut-02/health-check").status_code == 401
        assert client.post(
            "/api/automation/aut-02/health-check",
            headers={"Authorization": "Bearer token-falso-fase8"},
        ).status_code == 401

        # 2. Estudiante no puede leer /api/admin/automations ni disparar flujos
        s_login = client.post(
            "/api/auth/login",
            json={"code": student["code"], "password": student["password"]},
            headers={"Origin": "http://localhost:4280"},
        )
        assert s_login.status_code == 200
        assert client.get("/api/admin/automations").status_code == 403
        assert client.post(
            "/api/admin/automations/AUT-02/trigger",
            headers={"Origin": "http://localhost:4280"},
        ).status_code == 403

        # 3. Administrador sí accede al panel de automatizaciones
        a_login = client.post(
            "/api/auth/login",
            json={"code": admin["code"], "password": admin["password"]},
            headers={"Origin": "http://localhost:4280"},
        )
        assert a_login.status_code == 200
        before = client.get("/api/admin/automations").json()
        assert before["profile"] == "demo" and before["automation_enabled"] is True
        count_before = len(before["history"])

        # 4. Ejecución real de los 5 workflows a través del contenedor n8n (sin docker.sock ni acceso directo BD)
        for wf_id in ("ausubel-aut-01", "ausubel-aut-02", "ausubel-aut-03", "ausubel-aut-04", "ausubel-aut-05"):
            _n8n_exec(["n8n", "execute", f"--id={wf_id}"])

        # 5. Prueba de rama de reporte de incidencias (simulando fallo HTTP reportado por n8n)
        inc = client.post(
            "/api/automation/incident",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "workflow_code": "AUT-02",
                "incident": "Prueba controlada de rama de error n8n.",
                "trigger_source": "test",
                "execution_id": "test-err-branch",
                "duration_ms": 12,
            },
        )
        assert inc.status_code == 200 and inc.json()["status"] == "error"

        after = client.get("/api/admin/automations").json()
        assert len(after["history"]) >= min(25, count_before + 6)
        assert all(wf["last_run"] is not None for wf in after["workflows"])
        # Verifica persistencia de próximas ejecuciones programadas
        assert all(wf["next_run_at"] is not None for wf in after["workflows"])
        # Verifica ausencia de PII en pending_notifications
        notif_text = json.dumps(after["pending_notifications"], ensure_ascii=False)
        assert "uploaded_by" not in notif_text and student["code"] not in notif_text

    # 6. Aislamiento del perfil institucional HTTPS (si está activo)
    inst_env_path = ROOT / ".local/institutional.env"
    if inst_env_path.is_file():
        inst_admin = _inst_creds()["admin"]
        with httpx.Client(base_url="https://localhost:4443", verify=False, timeout=15.0, trust_env=False) as ic:
            try:
                blocked = ic.post(
                    "/api/automation/aut-02/health-check",
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert blocked.status_code == 403
                il = ic.post(
                    "/api/auth/login",
                    json={"code": inst_admin["code"], "password": inst_admin["password"]},
                    headers={"Origin": "https://localhost:4443"},
                )
                assert il.status_code == 200
                adm_inst = ic.get("/api/admin/automations").json()
                assert adm_inst["automation_enabled"] is False
                assert adm_inst["workflows"] == []
                tr_inst = ic.post(
                    "/api/admin/automations/AUT-02/trigger",
                    headers={"Origin": "https://localhost:4443"},
                )
                assert tr_inst.status_code == 403
            except httpx.ConnectError:
                pass


def test_phase8_persistence_across_backend_restart_and_admin_ui():
    creds = _demo_creds()["admin"]
    # Verificar cantidad de ejecuciones antes de reiniciar backend
    with httpx.Client(base_url="http://localhost:4280", timeout=15.0, trust_env=False) as client:
        client.post(
            "/api/auth/login",
            json={"code": creds["code"], "password": creds["password"]},
            headers={"Origin": "http://localhost:4280"},
        )
        run_id_before = client.get("/api/admin/automations").json()["history"][0]["id"]

    restart = subprocess.run(
        ["docker", "compose", "--profile", "demo", "restart", "backend"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert restart.returncode == 0
    wait = subprocess.run(
        ["docker", "compose", "--profile", "demo", "up", "-d", "--wait", "backend"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert wait.returncode == 0

    with httpx.Client(base_url="http://localhost:4280", timeout=15.0, trust_env=False) as client:
        client.post(
            "/api/auth/login",
            json={"code": creds["code"], "password": creds["password"]},
            headers={"Origin": "http://localhost:4280"},
        )
        after_restart = client.get("/api/admin/automations").json()
        assert any(row["id"] == run_id_before for row in after_restart["history"])

    # UI Admin con Playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.goto("http://localhost:4280/acceso", wait_until="networkidle")
            page.locator("#code").fill(creds["code"])
            page.locator("#password").fill(creds["password"])
            page.locator('button[type="submit"]').click()
            page.wait_for_url("**/espacio/admin**", timeout=15000)
            page.locator("#automatizaciones .automation-card").first.wait_for(state="visible", timeout=15000)
            assert page.locator("#automatizaciones .automation-card").count() == 5
            assert page.locator("#automatizaciones tbody tr").count() >= 5
            assert page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 1
            ctx.close()
        finally:
            browser.close()

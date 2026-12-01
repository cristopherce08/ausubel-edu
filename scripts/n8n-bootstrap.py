#!/usr/bin/env python3
"""Inicializa de forma idempotente n8n local (usuario, credencial protegida y flujos AUT-01..AUT-05)."""
import argparse
import json
from pathlib import Path
import subprocess

import httpx


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_IDS = (
    "ausubel-aut-01",
    "ausubel-aut-02",
    "ausubel-aut-03",
    "ausubel-aut-04",
    "ausubel-aut-05",
)


def _read_env() -> dict[str, str]:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        raise SystemExit("No existe .env; ejecuta primero python3 scripts/configure.py")
    data: dict[str, str] = {}
    for line in env_path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data


def _n8n_exec(args: list[str], *, stdin_text: str | None = None) -> str:
    cmd = ["docker", "compose", "--profile", "demo", "--profile", "automation", "exec", "-T", "n8n", *args]
    proc = subprocess.run(cmd, cwd=ROOT, input=stdin_text, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise SystemExit(f"Error ejecutando {' '.join(args)}: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-smoke", action="store_true", help="Ejecuta AUT-01..AUT-05 desde n8n CLI al finalizar")
    args = parser.parse_args()

    env = _read_env()
    token = env.get("AUTOMATION_TOKEN", "")
    password = env.get("N8N_BASIC_AUTH_PASSWORD", "")
    port = env.get("N8N_PORT", "5678")
    if not token or not password:
        raise SystemExit("Faltan AUTOMATION_TOKEN o N8N_BASIC_AUTH_PASSWORD en .env")

    base_url = f"http://127.0.0.1:{port}"
    email = "ausubel-ops@ausubel.local"
    with httpx.Client(base_url=base_url, timeout=15.0, trust_env=False) as client:
        settings = client.get("/rest/settings").json()["data"]
        if settings["userManagement"]["showSetupOnFirstLoad"]:
            resp = client.post(
                "/rest/owner/setup",
                json={"email": email, "firstName": "Ausubel", "lastName": "Operador", "password": password},
            )
            if resp.status_code != 200:
                raise SystemExit(f"No se pudo crear usuario local en n8n ({resp.status_code}): {resp.text}")
        else:
            resp = client.post("/rest/login", json={"emailOrLdapLoginId": email, "password": password})
            if resp.status_code != 200:
                raise SystemExit(f"No se pudo autenticar en n8n ({resp.status_code}): {resp.text}")
        projects = client.get("/rest/projects/my-projects")
        projects.raise_for_status()
        personal = next((p for p in projects.json()["data"] if p.get("type") == "personal"), None)
        if personal is None:
            raise SystemExit("No se encontró proyecto personal en n8n")
        project_id = personal["id"]

    cred_payload = json.dumps(
        [
            {
                "id": "ausubel-http-auth-cred",
                "name": "Ausubel Demo Automation Token",
                "type": "httpHeaderAuth",
                "data": {"name": "X-Ausubel-Automation-Token", "value": token},
            }
        ]
    )
    import_cred_sh = (
        f"cat > /tmp/ausubel-cred.json && "
        f"n8n import:credentials --input=/tmp/ausubel-cred.json --projectId={project_id} && "
        f"rm -f /tmp/ausubel-cred.json"
    )
    _n8n_exec(["sh", "-ec", import_cred_sh], stdin_text=cred_payload)
    _n8n_exec(["n8n", "import:workflow", "--separate", "--input=/opt/ausubel-workflows", f"--projectId={project_id}"])
    for wf_id in WORKFLOW_IDS:
        _n8n_exec(["n8n", "update:workflow", f"--id={wf_id}", "--active=true"])

    print(f"n8n inicializado para proyecto {project_id}: credencial + {len(WORKFLOW_IDS)} flujos activos.")

    if args.execute_smoke:
        for wf_id in WORKFLOW_IDS:
            out = _n8n_exec(["n8n", "execute", f"--id={wf_id}"])
            print(f"=== n8n execute {wf_id} ===")
            print(out.strip()[:400])


if __name__ == "__main__":
    main()

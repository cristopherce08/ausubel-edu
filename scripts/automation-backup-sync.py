#!/usr/bin/env python3
"""Sincroniza en el equipo anfitrión la coordinación AUT-05 de respaldo cifrado sin docker.sock."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import httpx


ROOT = Path(__file__).resolve().parents[1]


def _read_env_map(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise SystemExit(f"No existe {path.relative_to(ROOT)}; ejecuta python3 scripts/configure.py")
    data: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip()
    return data


def _latest_backup_archive(profile: str) -> Path:
    backup_dir = ROOT / ".local/backups" / profile
    archives = sorted(backup_dir.glob("*.ausubel-aes"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not archives:
        raise SystemExit(f"No se generó archivo .ausubel-aes en {backup_dir}")
    return archives[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-verify", action="store_true", help="Omite la verificación en entorno aislado tras cifrar")
    args = parser.parse_args()

    env = _read_env_map(ROOT / ".env")
    token = env.get("AUTOMATION_TOKEN", "")
    base_url = env.get("APP_ORIGIN", "http://localhost:4280").rstrip("/")
    if not token:
        raise SystemExit("AUTOMATION_TOKEN vacío en .env; ejecuta python3 scripts/configure.py")

    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(base_url=base_url, timeout=30.0, trust_env=False) as client:
        coord = client.post("/api/automation/aut-05/backup-coordinate", headers=headers, json={"trigger_source": "test"})
        if coord.status_code != 200:
            raise SystemExit(f"Error coordinando AUT-05 ({coord.status_code}): {coord.text}")
        ticket = coord.json()
        coordination_id = ticket["summary"]["coordination_id"]

        proc_create = subprocess.run(
            ["uv", "run", "--no-project", "--python", "3.12", "--with", "cryptography", "python", "scripts/protected-backup.py", "demo", "create"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc_create.returncode != 0:
            raise SystemExit(f"Fallo en protected-backup.py create: {proc_create.stderr or proc_create.stdout}")

        archive = _latest_backup_archive("demo")
        digest = sha256(archive.read_bytes()).hexdigest()

        verified = True
        err_msg: str | None = None
        if not args.skip_verify:
            proc_verify = subprocess.run(
                ["uv", "run", "--no-project", "--python", "3.12", "--with", "cryptography", "python", "scripts/protected-backup.py", "demo", "verify"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            verified = proc_verify.returncode == 0
            if not verified:
                err_msg = (proc_verify.stderr or proc_verify.stdout).strip()[:240]

        confirm = client.post(
            "/api/automation/aut-05/confirm",
            headers=headers,
            json={
                "coordination_id": coordination_id,
                "verified": verified,
                "archive_name": archive.name,
                "archive_sha256": digest,
                "error": err_msg,
            },
        )
        confirm.raise_for_status()
        print(json.dumps(confirm.json(), indent=2, ensure_ascii=False))
        if not verified:
            sys.exit(1)


if __name__ == "__main__":
    main()

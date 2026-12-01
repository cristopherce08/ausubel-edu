"""Comprobación integral de prerequisitos locales antes de instalar o iniciar Ausubel Edu."""
import argparse
import json
from pathlib import Path
import platform
import shutil
import socket
import stat
import subprocess


ROOT = Path(__file__).resolve().parents[1]
KEY_DIR = Path.home() / ".local/share/ausubel-edu/keys"


def _cmd(args: list[str], env: dict[str, str] | None = None) -> tuple[bool, str]:
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, check=False, env=env)
    out = (proc.stdout or proc.stderr).strip()
    return proc.returncode == 0, out


def _port_state(port: int) -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return "in_use" if sock.connect_ex(("127.0.0.1", port)) == 0 else "free"


def check_environment() -> dict:
    disk = shutil.disk_usage(ROOT)
    free_gb = round(disk.free / (1024**3), 1)
    tools = {}
    for name, cmd in (
        ("docker", ["docker", "--version"]),
        ("docker_compose", ["docker", "compose", "version"]),
        ("python3", ["python3", "--version"]),
        ("uv", ["uv", "--version"]),
        ("node", ["node", "--version"]),
        ("npm", ["npm", "--version"]),
    ):
        ok, out = _cmd(cmd)
        tools[name] = {"available": ok, "version": out.splitlines()[0] if ok and out else None}

    docker_daemon, _ = _cmd(["docker", "info", "--format", "{{.ServerVersion}}"])
    ok_ollama, ollama_list = _cmd(
        ["ollama", "list"],
        env={**__import__("os").environ, "OLLAMA_HOST": "127.0.0.1:11434"},
    )
    models_present = []
    if ok_ollama:
        for line in ollama_list.splitlines()[1:]:
            parts = line.split()
            if parts:
                models_present.append(parts[0])
    chat_ok = any(m.startswith("qwen3:4b") for m in models_present)
    embed_ok = any(m.startswith("bge-m3") for m in models_present)

    key_status = {}
    for p in ("demo", "institutional"):
        fk = KEY_DIR / f"{p}-fields.key"
        bk = KEY_DIR / f"{p}-backup.key"
        key_status[p] = {
            "fields_exists": fk.is_file(),
            "fields_mode": oct(stat.S_IMODE(fk.stat().st_mode)) if fk.is_file() else None,
            "backup_exists": bk.is_file(),
            "backup_mode": oct(stat.S_IMODE(bk.stat().st_mode)) if bk.is_file() else None,
        }

    running_containers = []
    ok_ps, ps_out = _cmd(["docker", "ps", "--format", "{{.Names}}"])
    if ok_ps:
        running_containers = [line for line in ps_out.splitlines() if line.startswith("ausubel-")]

    warnings = []
    if free_gb < 10.0:
        warnings.append(f"Espacio libre limitado ({free_gb} GB); se recomiendan >= 10 GB")
    if not docker_daemon:
        warnings.append("Docker Desktop / daemon no responde")
    if not ok_ollama:
        warnings.append("Ollama local no responde en 127.0.0.1:11434")
    if ok_ollama and not (chat_ok and embed_ok):
        warnings.append("Faltan modelos requeridos en Ollama local (qwen3:4b y/o bge-m3:latest)")

    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "disk_free_gb": free_gb,
        "tools": tools,
        "docker_daemon": docker_daemon,
        "ollama": {
            "available": ok_ollama,
            "host": "127.0.0.1:11434",
            "qwen3_4b": chat_ok,
            "bge_m3": embed_ok,
            "models": models_present,
        },
        "ports": {
            "http_4280": _port_state(4280),
            "https_4443": _port_state(4443),
            "postgres_host_5432": _port_state(5432),
            "qdrant_host_6333": _port_state(6333),
        },
        "files": {
            "demo_env": (ROOT / ".env").is_file(),
            "institutional_env": (ROOT / ".local/institutional.env").is_file(),
            "local_tls_cert": (ROOT / ".local/tls/localhost.crt").is_file(),
            "keys": key_status,
        },
        "running_ausubel_containers": running_containers,
        "warnings": warnings,
        "ready": not warnings and all(t["available"] for t in tools.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Devuelve código de salida distinto de 0 si hay advertencias")
    args = parser.parse_args()
    result = check_environment()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.strict and not result["ready"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

"""Ejecuta inspección o migración verificable de conversaciones históricas hacia AES-256-GCM."""
import argparse
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("demo", "institutional"), required=True)
    parser.add_argument("--apply", action="store_true", help="Cifra y verifica las filas históricas pendientes")
    args = parser.parse_args()

    compose = (
        ["docker", "compose", "--env-file", ".local/institutional.env", "--profile", "institutional"]
        if args.profile == "institutional"
        else ["docker", "compose", "--profile", "demo"]
    )
    cmd = [*compose, "exec", "-T", "backend", "python", "-m", "app.tutor.protection"]
    if args.apply:
        cmd.append("--apply")
    raise SystemExit(subprocess.run(cmd, cwd=ROOT, check=False).returncode)


if __name__ == "__main__":
    main()

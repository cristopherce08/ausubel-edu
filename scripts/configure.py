#!/usr/bin/env python3
"""Genera la configuración local sin sobrescribir archivos existentes."""
import argparse
import os
from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--institutional", action="store_true", help="Configura el perfil TLS local")
    args = parser.parse_args()
    values = dict(
        line.split("=", 1) for line in (ROOT / ".env.example").read_text().splitlines() if line
    )
    values["POSTGRES_PASSWORD"] = secrets.token_urlsafe(36)
    output = ROOT / ".env"
    if args.institutional:
        values.update(
            COMPOSE_PROJECT_NAME="ausubel-institutional",
            APP_ORIGIN=f"https://localhost:{values['TLS_PORT']}",
            APP_PROFILE="institutional",
            SESSION_COOKIE_SECURE="true",
        )
        output = ROOT / ".local/institutional.env"
        output.parent.mkdir(mode=0o700, exist_ok=True)
    try:
        descriptor = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print(f"Configuración local conservada en {output.relative_to(ROOT)}")
        return
    with os.fdopen(descriptor, "w") as stream:
        stream.writelines(f"{key}={value}\n" for key, value in values.items())
    print(f"Configuración local creada en {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

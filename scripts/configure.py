#!/usr/bin/env python3
"""Genera la configuración local sin sobrescribir archivos existentes."""
import argparse
import os
from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[1]
AUTOMATION_DEFAULTS = {
    "AUTOMATION_TOKEN": lambda: secrets.token_urlsafe(36),
    "N8N_BASIC_AUTH_USER": lambda: "ausubel_ops",
    "N8N_BASIC_AUTH_PASSWORD": lambda: f"Ausubel1!{secrets.token_urlsafe(18)}",
    "N8N_ENCRYPTION_KEY": lambda: secrets.token_hex(32),
    "N8N_PORT": lambda: "5678",
}


def _ensure_demo_automation_keys(output: Path) -> bool:
    existing_lines = output.read_text().splitlines()
    existing_keys = {line.split("=", 1)[0] for line in existing_lines if "=" in line}
    additions: list[str] = []
    updated_lines = list(existing_lines)
    changed = False
    for key, factory in AUTOMATION_DEFAULTS.items():
        if key not in existing_keys:
            additions.append(f"{key}={factory()}")
            changed = True
        else:
            for idx, line in enumerate(updated_lines):
                if line.startswith(f"{key}=") and not line.split("=", 1)[1].strip():
                    updated_lines[idx] = f"{key}={factory()}"
                    changed = True
    if changed:
        content = "\n".join(updated_lines + additions) + "\n"
        output.write_text(content)
        os.chmod(output, 0o600)
    return changed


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
        for key in AUTOMATION_DEFAULTS:
            values.pop(key, None)
        output = ROOT / ".local/institutional.env"
        output.parent.mkdir(mode=0o700, exist_ok=True)
    else:
        for key, factory in AUTOMATION_DEFAULTS.items():
            if not values.get(key):
                values[key] = factory()
    try:
        descriptor = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if not args.institutional and _ensure_demo_automation_keys(output):
            print(f"Claves de automatización completadas en {output.relative_to(ROOT)}")
            return
        print(f"Configuración local conservada en {output.relative_to(ROOT)}")
        return
    with os.fdopen(descriptor, "w") as stream:
        stream.writelines(f"{key}={value}\n" for key, value in values.items())
    print(f"Configuración local creada en {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

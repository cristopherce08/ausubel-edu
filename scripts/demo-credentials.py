#!/usr/bin/env python3
"""Crea credenciales ficticias con permisos locales y sin mostrar los secretos."""
import argparse
import json
import os
from pathlib import Path
import secrets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--institutional", action="store_true")
    args = parser.parse_args()
    accounts = (
        ("student", "DEMO-EST"),
        ("teacher", "DEMO-DOC"),
        ("researcher", "DEMO-INV"),
        ("admin", "DEMO-ADM"),
    )
    local = Path(__file__).resolve().parents[1] / ".local"
    local.mkdir(mode=0o700, exist_ok=True)
    filename = "institutional-credentials.json" if args.institutional else "demo-credentials.json"
    path = local / filename
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print(f"Credenciales conservadas en .local/{filename}")
        return
    with os.fdopen(descriptor, "w") as stream:
        json.dump(
            [
                {"role": role, "code": code, "password": secrets.token_urlsafe(18)}
                for role, code in accounts
            ],
            stream,
            indent=2,
        )
        stream.write("\n")
    print(f"Credenciales ficticias guardadas en .local/{filename}")


if __name__ == "__main__":
    main()

"""Gestión versionada y segura de claves locales por perfil."""
import argparse
from base64 import b64decode, b64encode
from datetime import UTC, datetime
import json
from os import O_CREAT, O_EXCL, O_WRONLY, open as open_fd, urandom
from pathlib import Path
from secrets import token_bytes
import stat
import subprocess
import sys


ROOT_DIR = Path(__file__).resolve().parents[1]
KEY_ROOT = Path.home() / ".local/share/ausubel-edu/keys"
BACKUP_DIR = KEY_ROOT / "backups"
PROFILES = ("demo", "institutional")


def compose_args(profile: str) -> list[str]:
    if profile == "institutional":
        return ["docker", "compose", "--env-file", ".local/institutional.env", "--profile", "institutional"]
    return ["docker", "compose", "--profile", "demo"]


def ensure_keys(profiles: tuple[str, ...] = PROFILES) -> dict:
    KEY_ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    KEY_ROOT.chmod(0o700)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    BACKUP_DIR.chmod(0o700)
    created = []
    for profile in profiles:
        for usage, mode in (("fields", 0o444), ("backup", 0o400)):
            target = KEY_ROOT / f"{profile}-{usage}.key"
            try:
                fd = open_fd(target, O_CREAT | O_EXCL | O_WRONLY, mode)
            except FileExistsError:
                continue
            with open(fd, "wb") as handle:
                handle.write(token_bytes(32))
            created.append(f"{profile}-{usage}")
    return {"created": created, "profiles": list(profiles)}


def load_fields_keyring(path: Path) -> tuple[int, str, dict[str, bytes]]:
    raw = path.read_bytes()
    if len(raw) == 32:
        return 1, "k1", {"k1": raw}
    data = json.loads(raw.decode("utf-8"))
    keys = {kid: b64decode(encoded, validate=True) for kid, encoded in data["keys"].items()}
    return int(data["version"]), str(data["active"]), keys


def status_report(profiles: tuple[str, ...] = PROFILES) -> dict:
    gitignore = (ROOT_DIR / ".gitignore").read_text() if (ROOT_DIR / ".gitignore").is_file() else ""
    dir_mode = oct(stat.S_IMODE(KEY_ROOT.stat().st_mode)) if KEY_ROOT.exists() else None
    report = {
        "directory_mode": dir_mode,
        "outside_repo": KEY_ROOT.resolve().parent != ROOT_DIR.resolve(),
        "gitignore_excludes_local": ".local/" in gitignore and ".env" in gitignore,
        "profiles": {},
    }
    for profile in profiles:
        fields_path = KEY_ROOT / f"{profile}-fields.key"
        backup_path = KEY_ROOT / f"{profile}-backup.key"
        info = {"fields_present": fields_path.is_file(), "backup_present": backup_path.is_file()}
        if fields_path.is_file():
            version, active, keys = load_fields_keyring(fields_path)
            info.update(
                version=version,
                active_key_id=active,
                available_key_ids=list(keys),
                fields_mode=oct(stat.S_IMODE(fields_path.stat().st_mode)),
            )
        if backup_path.is_file():
            info["backup_mode"] = oct(stat.S_IMODE(backup_path.stat().st_mode))
            info["backup_size_bytes"] = backup_path.stat().st_size
        escrow = sorted(BACKUP_DIR.glob(f"{profile}-fields-*.key.aes")) if BACKUP_DIR.exists() else []
        info["escrow_archives"] = [item.name for item in escrow[-5:]]
        report["profiles"][profile] = info
    return report


def _aesgcm(key: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(key)


def rotate_profile(profile: str, *, apply: bool) -> dict:
    ensure_keys((profile,))
    fields_path = KEY_ROOT / f"{profile}-fields.key"
    backup_path = KEY_ROOT / f"{profile}-backup.key"
    version, active, keys = load_fields_keyring(fields_path)
    next_index = max((int(kid[1:]) for kid in keys if kid.startswith("k") and kid[1:].isdigit()), default=len(keys)) + 1
    next_kid = f"k{next_index}"
    plan = {
        "profile": profile,
        "mode": "apply" if apply else "preview",
        "previous_version": version,
        "previous_active": active,
        "next_active": next_kid,
        "preserved_keys": list(keys),
    }
    if not apply:
        return plan

    BACKUP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    escrow_name = f"{profile}-fields-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}.key.aes"
    escrow_path = BACKUP_DIR / escrow_name
    backup_key = backup_path.read_bytes()
    nonce = urandom(12)
    prior_bytes = fields_path.read_bytes()
    sealed_escrow = nonce + _aesgcm(backup_key).encrypt(nonce, prior_bytes, f"ausubel:key-escrow:{profile}:{active}".encode())
    fd = open_fd(escrow_path, O_CREAT | O_EXCL | O_WRONLY, 0o400)
    with open(fd, "wb") as handle:
        handle.write(sealed_escrow)

    keys[next_kid] = token_bytes(32)
    payload = json.dumps(
        {
            "version": 2,
            "active": next_kid,
            "rotated_at": datetime.now(UTC).isoformat(),
            "keys": {kid: b64encode(material).decode("ascii") for kid, material in keys.items()},
        },
        indent=2,
    ).encode("utf-8")

    # Preserva el inodo en montajes bind de Docker sobre macOS antes de devolver 0444.
    fields_path.chmod(0o600)
    try:
        fields_path.write_bytes(payload)
    finally:
        fields_path.chmod(0o444)

    plan["escrow_archive"] = escrow_name
    plan["available_keys"] = list(keys)
    return plan


def verify_profile(profile: str) -> dict:
    fields_path = KEY_ROOT / f"{profile}-fields.key"
    backup_path = KEY_ROOT / f"{profile}-backup.key"
    version, active, keys = load_fields_keyring(fields_path)
    fields_mode = stat.S_IMODE(fields_path.stat().st_mode)
    backup_mode = stat.S_IMODE(backup_path.stat().st_mode)
    for kid, material in keys.items():
        if len(material) != 32:
            raise SystemExit(f"Clave inválida {kid} en {profile}")
        nonce = urandom(12)
        aad = f"ausubel:verify:{profile}:{kid}".encode()
        pt = b"verificacion-ausubel"
        ct = _aesgcm(material).encrypt(nonce, pt, aad)
        assert _aesgcm(material).decrypt(nonce, ct, aad) == pt
    assert len(backup_path.read_bytes()) == 32
    assert fields_mode == 0o444, f"Permiso inesperado en fields.key: {oct(fields_mode)}"
    assert backup_mode == 0o400, f"Permiso inesperado en backup.key: {oct(backup_mode)}"
    return {
        "profile": profile,
        "version": version,
        "active": active,
        "verified_keys": list(keys),
        "fields_mode": oct(fields_mode),
        "backup_mode": oct(backup_mode),
        "ok": True,
    }


def run_rewrap(profile: str, *, apply: bool) -> int:
    cmd = [*compose_args(profile), "exec", "-T", "backend", "python", "-m", "app.platform.keys", "rewrap"]
    if apply:
        cmd.append("--apply")
    return subprocess.run(cmd, cwd=ROOT_DIR, check=False).returncode


def main() -> None:
    if len(sys.argv) == 1:
        ensure_keys()
        print("Claves locales preparadas.")
        return

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ensure", help="Crea claves faltantes sin sobrescribir existentes")
    sub.add_parser("status", help="Muestra estado de claves y permisos sin exponer secretos")
    rot = sub.add_parser("rotate", help="Rota la clave activa manteniendo claves históricas")
    rot.add_argument("--profile", choices=PROFILES, required=True)
    rot.add_argument("--apply", action="store_true")
    rw = sub.add_parser("rewrap", help="Re-envuelve registros en PostgreSQL hacia la clave activa")
    rw.add_argument("--profile", choices=PROFILES, required=True)
    rw.add_argument("--apply", action="store_true")
    vf = sub.add_parser("verify", help="Verifica permisos e integridad criptográfica de todas las claves")
    vf.add_argument("--profile", choices=PROFILES, default="demo")
    args = parser.parse_args()

    if args.command == "ensure":
        print(json.dumps(ensure_keys(), indent=2, ensure_ascii=False))
    elif args.command == "status":
        print(json.dumps(status_report(), indent=2, ensure_ascii=False))
    elif args.command == "rotate":
        print(json.dumps(rotate_profile(args.profile, apply=args.apply), indent=2, ensure_ascii=False))
    elif args.command == "rewrap":
        raise SystemExit(run_rewrap(args.profile, apply=args.apply))
    elif args.command == "verify":
        print(json.dumps(verify_profile(args.profile), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

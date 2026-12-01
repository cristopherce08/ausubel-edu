#!/usr/bin/env python3
"""Empaqueta la versión candidata 1.0.0-rc.1 verificando exclusión estricta de secretos y archivos locales."""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tarfile
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0-rc.1"
FORBIDDEN_FRAGMENTS = (
    ".local/",
    ".env",
    "node_modules/",
    "__pycache__/",
    ".angular/",
    ".pytest_cache/",
    ".ausubel-aes",
    "credentials.json",
)
FORBIDDEN_SUFFIXES = (".key", ".pem", ".crt", ".pyc")


def git_tracked_files() -> list[Path]:
    out = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    rel_paths = [Path(p) for p in out.decode("utf-8").split("\x00") if p]
    safe: list[Path] = []
    for rel in sorted(rel_paths):
        norm = rel.as_posix()
        if any(frag in norm for frag in FORBIDDEN_FRAGMENTS) and norm != ".env.example":
            raise SystemExit(f"BLOQUEADO: archivo rastreado prohibido en entrega: {norm}")
        if rel.suffix.lower() in FORBIDDEN_SUFFIXES:
            raise SystemExit(f"BLOQUEADO: extensión sensible rastreada: {norm}")
        full = ROOT / rel
        if full.is_file():
            safe.append(rel)
    return safe


def forbidden_secret_tokens() -> list[str]:
    tokens: list[str] = [
        "-----BEGIN " + "PRIVATE KEY-----",
        "-----BEGIN " + "RSA PRIVATE KEY-----",
        "-----BEGIN " + "EC PRIVATE KEY-----",
    ]
    for fname in (".local/demo-credentials.json", ".local/institutional-credentials.json"):
        p = ROOT / fname
        if p.is_file():
            for row in json.loads(p.read_text()):
                if row.get("password") and len(row["password"]) >= 10:
                    tokens.append(row["password"])
    for fname in (".env", ".local/institutional.env"):
        p = ROOT / fname
        if p.is_file():
            for line in p.read_text().splitlines():
                for key in ("POSTGRES_PASSWORD=", "AUTOMATION_TOKEN=", "N8N_BASIC_AUTH_PASSWORD=", "N8N_ENCRYPTION_KEY="):
                    if line.startswith(key) and "=" in line:
                        pw = line.split("=", 1)[1].strip()
                        if len(pw) >= 10:
                            tokens.append(pw)
    return tokens


def build_package(version: str = VERSION) -> dict:
    out_dir = ROOT / ".local/release"
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
    prefix = f"ausubel-edu-{version}"
    files = git_tracked_files()
    secrets = forbidden_secret_tokens()

    manifest_entries = []
    zip_path = out_dir / f"{prefix}.zip"
    tar_path = out_dir / f"{prefix}.tar.gz"
    manifest_path = out_dir / f"{prefix}.MANIFEST.sha256"
    meta_path = out_dir / f"{prefix}.metadata.json"

    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as zf, tarfile.open(tar_path, "w:gz") as tf:
        for rel in files:
            full = ROOT / rel
            data = full.read_bytes()
            text = data.decode("utf-8", errors="ignore")
            for tok in secrets:
                if tok in text:
                    raise SystemExit(f"BLOQUEADO: posible secreto detectado en {rel.as_posix()}")
            digest = sha256(data).hexdigest()
            arcname = f"{prefix}/{rel.as_posix()}"
            zf.writestr(arcname, data)
            info = tarfile.TarInfo(name=arcname)
            info.size = len(data)
            info.mode = 0o755 if full.stat().st_mode & 0o111 else 0o644
            info.mtime = 0
            tf.addfile(info, BytesIO(data))
            manifest_entries.append({"path": rel.as_posix(), "size_bytes": len(data), "sha256": digest})

    lines = [f"{item['sha256']}  {prefix}/{item['path']}" for item in manifest_entries]
    zip_hash = sha256(zip_path.read_bytes()).hexdigest()
    tar_hash = sha256(tar_path.read_bytes()).hexdigest()
    lines.append(f"{zip_hash}  {zip_path.name}")
    lines.append(f"{tar_hash}  {tar_path.name}")
    manifest_path.write_text("\n".join(lines) + "\n")

    git_rev = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT).decode().strip()
    meta = {
        "version": version,
        "git_commit": git_rev,
        "created_at": datetime.now(UTC).isoformat(),
        "tracked_files_count": len(manifest_entries),
        "zip_archive": zip_path.name,
        "zip_size_bytes": zip_path.stat().st_size,
        "zip_sha256": zip_hash,
        "tar_archive": tar_path.name,
        "tar_size_bytes": tar_path.stat().st_size,
        "tar_sha256": tar_hash,
        "manifest": manifest_path.name,
        "secret_patterns_checked": len(secrets),
        "secrets_found": 0,
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return meta


def check_clean_tree() -> dict:
    files = git_tracked_files()
    secrets = forbidden_secret_tokens()
    for rel in files:
        text = (ROOT / rel).read_bytes().decode("utf-8", errors="ignore")
        for tok in secrets:
            if tok in text:
                raise SystemExit(f"BLOQUEADO: posible secreto detectado en {rel.as_posix()}")
    return {
        "tracked_files_count": len(files),
        "secret_patterns_checked": len(secrets),
        "secrets_found": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=VERSION)
    parser.add_argument("--check-only", action="store_true", help="Verifica secretos sin generar comprimidos")
    args = parser.parse_args()
    payload = check_clean_tree() if args.check_only else build_package(args.version)
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

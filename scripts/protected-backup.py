"""Copias de seguridad consolidadas cifradas AES-256-GCM y verificación en entorno aislado."""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
import json
from os import O_CREAT, O_EXCL, O_WRONLY, open as open_fd, urandom
from pathlib import Path
from secrets import token_hex
import shutil
import subprocess
import tarfile
from time import sleep
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
LIMIT = 512 * 1024 * 1024
PG_IMAGE = "postgres:17-alpine"
QDRANT_IMAGE = "qdrant/qdrant:v1.15.5"


def run(args: list[str], data: bytes | None = None, *, max_bytes: int = LIMIT) -> bytes:
    proc = subprocess.run(args, cwd=ROOT, input=data, capture_output=True, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise SystemExit(f"Error ejecutando {' '.join(args[:5])}: {err or proc.returncode}")
    if len(proc.stdout) > max_bytes:
        raise SystemExit("El flujo superó el límite de seguridad configurado")
    return proc.stdout


def aad(profile: str) -> bytes:
    return f"ausubel:backup:v1:{profile}".encode()


def _cipher(profile: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key_path = Path.home() / ".local/share/ausubel-edu/keys" / f"{profile}-backup.key"
    raw = key_path.read_bytes()
    if len(raw) != 32:
        raise SystemExit(f"Clave de respaldo inválida para {profile}")
    return AESGCM(raw)


def compose(profile: str) -> list[str]:
    if profile == "institutional":
        return ["docker", "compose", "--env-file", ".local/institutional.env", "--profile", "institutional"]
    return ["docker", "compose", "--profile", "demo"]


def backend_image(profile: str) -> str:
    return "ausubel-institutional-backend:latest" if profile == "institutional" else "ausubel-edu-backend:latest"


def file_hashes(document_tar: bytes) -> dict[str, str]:
    digests: dict[str, str] = {}
    with tarfile.open(fileobj=BytesIO(document_tar), mode="r:*") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            rel = member.name.lstrip("./")
            if rel.startswith("storage/"):
                rel = rel[len("storage/"):]
            extracted = archive.extractfile(member)
            if extracted:
                digests[rel] = sha256(extracted.read()).hexdigest()
    return digests


def _unpack_documents(document_tar: bytes, dest: Path) -> dict[str, str]:
    digests: dict[str, str] = {}
    with tarfile.open(fileobj=BytesIO(document_tar), mode="r:*") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            rel = Path(member.name.lstrip("./"))
            if rel.parts and rel.parts[0] == "storage":
                rel = Path(*rel.parts[1:])
            if not rel.parts or ".." in rel.parts or rel.is_absolute():
                continue
            extracted = archive.extractfile(member)
            if extracted is None:
                continue
            data = extracted.read()
            out = dest / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            out.chmod(0o644)
            digests[rel.as_posix()] = sha256(data).hexdigest()
    return digests


def _collect_qdrant_and_config(profile: str) -> tuple[dict[str, bytes], dict[str, int], dict]:
    script = r"""
import json, tarfile, io
from base64 import b64encode
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from app.config import get_settings
from app.db import engine
from app.study.private import keyring_summary

s = get_settings()
collections = httpx.get(f"{s.qdrant_url}/collections", timeout=10).json()["result"]["collections"]
snapshots = {}
points = {}
for col in collections:
    name = col["name"]
    info = httpx.get(f"{s.qdrant_url}/collections/{name}", timeout=10).json()["result"]
    points[name] = int(info.get("points_count", 0))
    created = httpx.post(f"{s.qdrant_url}/collections/{name}/snapshots", timeout=60).json()["result"]["name"]
    try:
        blob = httpx.get(f"{s.qdrant_url}/collections/{name}/snapshots/{created}", timeout=60).content
        snapshots[name] = b64encode(blob).decode("ascii")
    finally:
        httpx.delete(f"{s.qdrant_url}/collections/{name}/snapshots/{created}", timeout=20)

with Session(engine) as db:
    alembic_rev = db.execute(select(__import__("sqlalchemy").text("version_num FROM alembic_version"))).scalar()
keyring = keyring_summary(s.study_field_key)
config = {
    "profile": s.app_profile,
    "origin": s.app_origin,
    "release_candidate": "1.0.0-rc.1",
    "alembic_revision": alembic_rev,
    "keyring": keyring,
    "ollama_chat_model": s.ollama_chat_model,
    "ollama_embed_model": s.ollama_embed_model,
    "tutor_prompt_version": s.tutor_prompt_version,
    "tutor_retention_days": s.tutor_retention_days,
    "tutor_concurrency": s.tutor_concurrency,
    "tutor_queue_max": s.tutor_queue_max,
    "qdrant_collections": points,
}
print(json.dumps({"snapshots": snapshots, "points": points, "config": config}))
"""
    raw = run([*compose(profile), "exec", "-T", "backend", "python", "-c", script], max_bytes=LIMIT)
    data = json.loads(raw.decode("utf-8"))
    from base64 import b64decode

    snapshots = {name: b64decode(encoded) for name, encoded in data["snapshots"].items()}
    return snapshots, data["points"], data["config"]


def create(profile: str) -> tuple[Path, Path]:
    out_dir = ROOT / ".local/backups" / profile
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    base_cmd = compose(profile)

    pg_dump = run([
        *base_cmd, "exec", "-T", "postgres", "pg_dump", "-U", "ausubel", "-d", "ausubel", "--format=custom", "--no-owner",
    ])
    docs_tar = run([*base_cmd, "exec", "-T", "backend", "tar", "-C", "/app", "-cf", "-", "storage"])
    qdrant_snaps, qdrant_points, sanitized_config = _collect_qdrant_and_config(profile)

    now = datetime.now(UTC)
    created_at = now.isoformat()
    config_bytes = json.dumps(sanitized_config, indent=2, ensure_ascii=False).encode("utf-8")

    members: list[tuple[str, bytes]] = [
        ("postgres.dump", pg_dump),
        ("documents.tar", docs_tar),
        ("config.json", config_bytes),
        *[(f"qdrant/{col}.snapshot", blob) for col, blob in sorted(qdrant_snaps.items())],
    ]
    manifest = {
        "created_at": created_at,
        "profile": profile,
        "versions": {
            "release": "1.0.0-rc.1",
            "alembic": sanitized_config["alembic_revision"],
            "postgres": PG_IMAGE,
            "qdrant": QDRANT_IMAGE,
            "keyring_version": sanitized_config["keyring"]["version"],
            "active_key_id": sanitized_config["keyring"]["active"],
        },
        "qdrant_expected_points": qdrant_points,
        "files": [
            {"name": name, "size_bytes": len(blob), "sha256": sha256(blob).hexdigest()}
            for name, blob in members
        ],
    }
    manifest_bytes = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")

    zip_buf = BytesIO()
    with ZipFile(zip_buf, "w", compression=ZIP_DEFLATED) as zf:
        for name, blob in members:
            zf.writestr(name, blob)
        zf.writestr("manifest.json", manifest_bytes)
    zip_bytes = zip_buf.getvalue()

    nonce = urandom(12)
    encrypted = nonce + _cipher(profile).encrypt(nonce, zip_bytes, aad(profile))
    stem = f"{now.strftime('%Y%m%d-%H%M%S')}-{token_hex(4)}"
    archive_path = out_dir / f"{stem}.ausubel-aes"
    manifest_path = out_dir / f"{stem}.manifest.json"

    fd = open_fd(archive_path, O_CREAT | O_EXCL | O_WRONLY, 0o600)
    with open(fd, "wb") as handle:
        handle.write(encrypted)

    external_manifest = {
        **manifest,
        "archive_filename": archive_path.name,
        "archive_size_bytes": len(encrypted),
        "archive_sha256": sha256(encrypted).hexdigest(),
    }
    manifest_path.write_text(json.dumps(external_manifest, indent=2, ensure_ascii=False) + "\n")
    manifest_path.chmod(0o600)
    return archive_path, manifest_path


def _restore_scratch(
    profile: str,
    pg_dump: bytes,
    docs_tar: bytes,
    qdrant_snaps: dict[str, bytes],
    expected_points: dict[str, int],
) -> dict:
    tok = token_hex(4)
    net = f"ausubel-verify-{tok}"
    pg_name = f"ausubel-verify-pg-{tok}"
    qd_name = f"ausubel-verify-qd-{tok}"
    scratch_root = ROOT / ".local/backups" / f"_verify-{tok}"
    storage_dir = scratch_root / "storage"
    snap_dir = scratch_root / "qdrant"
    storage_dir.mkdir(parents=True, exist_ok=True)
    snap_dir.mkdir(parents=True, exist_ok=True)
    scratch_root.chmod(0o755)
    storage_dir.chmod(0o755)

    field_key = Path.home() / ".local/share/ausubel-edu/keys" / f"{profile}-fields.key"
    doc_hashes = _unpack_documents(docs_tar, storage_dir)
    for col, blob in qdrant_snaps.items():
        (snap_dir / f"{col}.snapshot").write_bytes(blob)

    run(["docker", "network", "create", "--internal", net])
    try:
        run([
            "docker", "run", "-d", "--rm", "--name", pg_name, "--network", net,
            "-e", "POSTGRES_USER=ausubel", "-e", "POSTGRES_DB=ausubel",
            "-e", "POSTGRES_PASSWORD=verify-scratch-only-24chars",
            PG_IMAGE,
        ])
        run([
            "docker", "run", "-d", "--rm", "--name", qd_name, "--network", net,
            QDRANT_IMAGE,
        ])
        for _ in range(30):
            probe = subprocess.run(
                ["docker", "exec", pg_name, "pg_isready", "-U", "ausubel", "-d", "ausubel"],
                capture_output=True, check=False,
            )
            if probe.returncode == 0:
                break
            sleep(0.5)
        else:
            raise SystemExit("PostgreSQL aislado no respondió a tiempo")

        run([
            "docker", "exec", "-i", pg_name, "pg_restore",
            "-U", "ausubel", "-d", "ausubel", "--no-owner", "--exit-on-error",
        ], data=pg_dump)

        verify_script = r"""
import json, os
from hashlib import sha256
from pathlib import Path
from alembic.config import Config
from alembic import command
import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.config import get_settings
from app.curriculum.models import MaterialVersion
from app.db import engine
from app.research.analysis.models import StatisticalRun
from app.research.analysis.preparation import canonical
from app.research.models import Instrument, Response, Study, Version
from app.study.completion_models import AttendanceReview, Reflection
from app.study.private import reveal
from app.tutor.models import TutorTurn, TurnSource
from app.tutor.protection import source_excerpt, turn_texts

expected_points = json.loads(os.environ["VERIFY_EXPECTED_POINTS"])
doc_hashes = json.loads(Path("/verify_meta/doc_hashes.json").read_text())
snap_root = Path("/verify_qdrant")

# 1. Restaurar y verificar instantáneas de Qdrant si existen en el respaldo
restored_qdrant = {}
for _ in range(30):
    try:
        if httpx.get("http://""" + qd_name + r""":6333/readyz", timeout=2).status_code == 200:
            break
    except Exception:
        pass
    import time; time.sleep(0.5)

for snap_file in sorted(snap_root.glob("*.snapshot")):
    col = snap_file.stem
    with snap_file.open("rb") as fh:
        res = httpx.post(
            f"http://""" + qd_name + r""":6333/collections/{col}/snapshots/upload?priority=snapshot",
            files={"snapshot": (snap_file.name, fh, "application/octet-stream")},
            timeout=60,
        )
        assert res.status_code == 200, f"Fallo al restaurar colección {col}: {res.text}"
    info = httpx.get(f"http://""" + qd_name + r""":6333/collections/{col}", timeout=10).json()["result"]
    pts = int(info.get("points_count", 0))
    if col in expected_points:
        assert pts == expected_points[col], f"Puntos en {col}: {pts} != {expected_points[col]}"
    restored_qdrant[col] = pts

s = get_settings()
subprocess_alembic = __import__("subprocess").run(["alembic", "check"], capture_output=True, text=True, check=False)
assert subprocess_alembic.returncode == 0, f"alembic check falló en entorno restaurado: {subprocess_alembic.stderr}"
with Session(engine) as db:
    schema = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    argon2_bad = db.scalar(text("SELECT count(*) FROM user_accounts WHERE password_hash NOT LIKE '$argon2id$%'"))
    assert argon2_bad == 0
    accounts = db.scalar(text("SELECT count(*) FROM user_accounts"))
    sessions = db.scalar(text("SELECT count(*) FROM learning_sessions"))
    att = db.scalar(text("SELECT count(*) FROM intervention_attendance_reviews"))

    versions = db.scalars(select(MaterialVersion)).all()
    missing_docs = 0
    for v in versions:
        rel = f"{v.id}{v.suffix}"
        if doc_hashes.get(rel) != v.sha256:
            missing_docs += 1
    assert missing_docs == 0, f"Documentos faltantes o con huella inválida: {missing_docs}"

    refs = db.scalars(select(Reflection).where(Reflection.payload.is_not(None))).all()
    for r in refs:
        reveal(s, "reflection", r.session_id, r.payload)

    turns = db.scalars(select(TutorTurn)).all()
    sealed_turns = 0
    for t in turns:
        if t.payload is not None:
            turn_texts(s, t)
            sealed_turns += 1
    for src in db.scalars(select(TurnSource).where(TurnSource.payload.is_not(None))).all():
        source_excerpt(s, src)

    instruments = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Instrument))
    inst_versions = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Version))
    studies = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Study))
    submissions = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Response).where(Response.submitted_at.is_not(None)))

    stat_runs = db.scalars(select(StatisticalRun)).all()
    for sr in stat_runs:
        snap = reveal(s, "analysis_snapshot", sr.id, sr.snapshot)
        reveal(s, "analysis_result", sr.id, sr.result)
        reveal(s, "analysis_engine", sr.id, sr.engine_source)
        reveal(s, "analysis_report", sr.id, sr.report)
        assert sha256(canonical(snap["data"])).hexdigest() == sr.dataset_sha256

print(json.dumps({
    "schema": schema,
    "accounts_argon2id": accounts,
    "sessions": sessions,
    "reflections_verified": len(refs),
    "attendance_reviews": att,
    "verified_registered_documents": len(versions),
    "qdrant_collections_restored": restored_qdrant,
    "tutor_turns_total": len(turns),
    "tutor_turns_sealed_verified": sealed_turns,
    "research_studies": studies,
    "research_instruments": instruments,
    "research_instrument_versions": inst_versions,
    "research_submissions": submissions,
    "statistical_runs_verified": len(stat_runs),
}))
"""
        meta_dir = scratch_root / "meta"
        meta_dir.mkdir(exist_ok=True)
        (meta_dir / "doc_hashes.json").write_text(json.dumps(doc_hashes))
        (meta_dir / "verify.py").write_text(verify_script)
        meta_dir.chmod(0o755)
        (meta_dir / "doc_hashes.json").chmod(0o644)
        (meta_dir / "verify.py").chmod(0o644)
        snap_dir.chmod(0o755)
        for p in snap_dir.glob("*.snapshot"):
            p.chmod(0o644)

        origin = "https://localhost:4443" if profile == "institutional" else "http://localhost:4280"
        cookie_sec = "true" if profile == "institutional" else "false"
        out = run([
            "docker", "run", "--rm", "--network", net,
            "-e", "PYTHONPATH=/app",
            "-e", f"APP_PROFILE={profile}",
            "-e", f"APP_ORIGIN={origin}",
            "-e", f"SESSION_COOKIE_SECURE={cookie_sec}",
            "-e", f"POSTGRES_HOST={pg_name}",
            "-e", "POSTGRES_PORT=5432",
            "-e", "POSTGRES_USER=ausubel",
            "-e", "POSTGRES_DB=ausubel",
            "-e", "POSTGRES_PASSWORD=verify-scratch-only-24chars",
            "-e", f"QDRANT_URL=http://{qd_name}:6333",
            "-e", f"VERIFY_EXPECTED_POINTS={json.dumps(expected_points)}",
            "-v", f"{field_key}:/run/secrets/ausubel-fields:ro",
            "-v", f"{storage_dir}:/app/storage:ro",
            "-v", f"{snap_dir}:/verify_qdrant:ro",
            "-v", f"{meta_dir}:/verify_meta:ro",
            backend_image(profile),
            "python", "/verify_meta/verify.py",
        ])
        return json.loads(out.decode("utf-8"))
    finally:
        subprocess.run(["docker", "rm", "-f", pg_name, qd_name], capture_output=True, check=False)
        subprocess.run(["docker", "network", "rm", net], capture_output=True, check=False)
        shutil.rmtree(scratch_root, ignore_errors=True)


def verify(profile: str, path: Path) -> dict:
    raw = path.read_bytes()
    nonce, ciphertext = raw[:12], raw[12:]
    zip_bytes = _cipher(profile).decrypt(nonce, ciphertext, aad(profile))
    with ZipFile(BytesIO(zip_bytes), "r") as zf:
        names = set(zf.namelist())
        pg_dump = zf.read("postgres.dump")
        docs_tar = zf.read("documents.tar")
        manifest = json.loads(zf.read("manifest.json")) if "manifest.json" in names else None
        qdrant_snaps: dict[str, bytes] = {}
        for name in sorted(names):
            if name.startswith("qdrant/") and name.endswith(".snapshot"):
                col = Path(name).stem
                qdrant_snaps[col] = zf.read(name)
        if manifest:
            for item in manifest["files"]:
                member_bytes = zf.read(item["name"])
                assert len(member_bytes) == item["size_bytes"], f"Tamaño distinto en {item['name']}"
                assert sha256(member_bytes).hexdigest() == item["sha256"], f"SHA-256 distinto en {item['name']}"

    ext_manifest = path.with_suffix(".manifest.json")
    if ext_manifest.is_file():
        meta = json.loads(ext_manifest.read_text())
        assert meta["archive_size_bytes"] == len(raw)
        assert meta["archive_sha256"] == sha256(raw).hexdigest()

    expected_points = (manifest or {}).get("qdrant_expected_points", {})
    report = _restore_scratch(profile, pg_dump, docs_tar, qdrant_snaps, expected_points)
    return {
        "profile": profile,
        "backup": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "manifest_verified": manifest is not None,
        "archive_sha256": sha256(raw).hexdigest(),
        **report,
    }


def latest_backup(profile: str) -> Path:
    candidates = sorted((ROOT / ".local/backups" / profile).glob("*.ausubel-aes"))
    if not candidates:
        raise SystemExit(f"No hay respaldos en .local/backups/{profile}")
    return candidates[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["demo", "institutional"])
    parser.add_argument("action", choices=["create", "verify"])
    parser.add_argument("path", type=Path, nargs="?")
    args = parser.parse_args()

    if args.action == "create":
        archive, manifest = create(args.profile)
        print(json.dumps({
            "profile": args.profile,
            "archive": str(archive.relative_to(ROOT)),
            "manifest": str(manifest.relative_to(ROOT)),
        }, ensure_ascii=False))
    else:
        target = args.path or latest_backup(args.profile)
        print(json.dumps(verify(args.profile, target), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

# /// script
# requires-python = ">=3.12"
# dependencies = ["cryptography==49.0.0"]
# ///
"""Respalda un perfil local y ensaya la restauración en PostgreSQL desechable."""
from argparse import ArgumentParser
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
import json
from os import fsync, link, urandom
from pathlib import Path, PurePosixPath
import subprocess
from tarfile import open as tar_open
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ROOT = Path(__file__).resolve().parents[1]
KEYS = Path.home() / ".local/share/ausubel-edu/keys"
LIMIT = 384 * 1024 * 1024
MAGIC = b"AUSUBEL-BACKUP-v1\0"
DB_ARGS = ' -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
DOC_QUERY = "SELECT id::text || suffix, sha256 FROM material_versions ORDER BY id"
DUMP = "pg_dump" + DB_ARGS + " --format=custom --no-owner --no-acl"


def run(args: list[str], data: bytes | None = None, *, max_bytes: int = LIMIT) -> bytes:
    options = {"cwd": ROOT, "stderr": subprocess.DEVNULL}
    if data is not None:
        result = subprocess.run(args, input=data, stdout=subprocess.PIPE, timeout=120, **options)
        if result.returncode:
            raise RuntimeError(f"Falló {args[0]} durante el procesamiento de la copia")
        return result.stdout
    with subprocess.Popen(args, stdout=subprocess.PIPE, **options) as process:
        try:
            value = process.stdout.read(max_bytes + 1)
            if len(value) > max_bytes:
                raise RuntimeError("La operación supera el límite de respaldo local")
            if process.wait(timeout=120):
                raise RuntimeError(f"Falló {args[0]} durante el procesamiento de la copia")
            return value
        finally:
            if process.poll() is None:
                process.kill()


def aad(profile: str) -> bytes:
    return MAGIC + profile.encode()


def cipher(profile: str) -> AESGCM:
    key = (KEYS / f"{profile}-backup.key").read_bytes()
    if len(key) != 32:
        raise RuntimeError("La clave de respaldo debe tener 256 bits")
    return AESGCM(key)


def compose(profile: str) -> list[str]:
    base = ["docker", "compose"]
    if profile == "institutional":
        base += ["--env-file", ".local/institutional.env"]
    return base + ["--profile", profile, "exec", "-T"]


def file_hashes(document_tar: bytes) -> dict[str, str]:
    result = {}
    with tar_open(fileobj=BytesIO(document_tar), mode="r:") as archive:
        for member in archive:
            if member.isdir() and member.name == ".":
                continue
            name = PurePosixPath(member.name)
            if not member.isfile() or len(name.parts) != 1 or name.name in result:
                raise RuntimeError("La copia contiene una entrada documental no permitida")
            file = archive.extractfile(member)
            result[name.name] = sha256(file.read()).hexdigest()
    return result


def restore_scratch(dump: bytes, documents: bytes) -> dict:
    name = f"ausubel-restore-qa-{uuid4().hex[:10]}"
    run(["docker", "run", "-d", "--rm", "--name", name, "--network", "none", "--tmpfs",
         "/var/lib/postgresql/data:rw,mode=0700", "--tmpfs", "/restore-docs:rw,mode=0700", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
         "-e", "POSTGRES_DB=restore_qa", "postgres:17-alpine"])
    psql = ["docker", "exec", name, "psql", "-qAt", "-U", "postgres", "-d", "restore_qa", "-F", "\t", "-c"]
    try:
        limit = monotonic() + 30
        while True:
            try:
                run(psql + ["SELECT 1"])
                break
            except RuntimeError:
                if monotonic() > limit:
                    raise
                sleep(.5)
        run(["docker", "exec", "-i", name, "pg_restore", "-U", "postgres", "-d", "restore_qa", "--exit-on-error",
             "--no-owner", "--no-acl"], dump)
        expected = dict(line.split("\t") for line in run(psql + [DOC_QUERY]).decode().splitlines())
        originals = file_hashes(documents)
        run(["docker", "exec", "-i", name, "tar", "-xf", "-", "-C", "/restore-docs"], documents)
        restored_tar = run(["docker", "exec", name, "tar", "-cf", "-", "-C", "/restore-docs", "."])
        restored = file_hashes(restored_tar)
        if restored != originals:
            raise RuntimeError("La restauración del almacenamiento documental no coincide con la copia")
        if any(restored.get(key) != value for key, value in expected.items()):
            raise RuntimeError("Faltan documentos registrados o difieren sus huellas SHA-256")
        counts = run(psql + [
            "SELECT (SELECT count(*) FROM alembic_version),"
            "(SELECT count(*) FROM learning_sessions), (SELECT count(*) FROM study_reflections),"
            "(SELECT count(*) FROM intervention_attendance_reviews)"
        ]).decode().strip().split("\t")
        result = {"schema": run(psql + ["SELECT version_num FROM alembic_version"]).decode().strip(),
                  "sessions": int(counts[1]), "reflections": int(counts[2]), "attendance_reviews": int(counts[3]),
                  "verified_registered_documents": len(expected), "unreferenced_files": len(restored.keys() - expected.keys())}
        has_research = run(psql + ["SELECT to_regclass('research_studies') IS NOT NULL"]).decode().strip() == "t"
        if has_research:
            research = run(psql + [
                "SELECT (SELECT count(*) FROM research_studies),"
                "(SELECT count(*) FROM research_responses WHERE submitted_at IS NOT NULL AND grade IS NOT NULL)"
            ]).decode().strip().split("\t")
            result.update(research_studies=int(research[0]), research_submissions=int(research[1]))
        return result
    finally:
        run(["docker", "stop", "-t", "4", name])


def create(profile: str) -> Path:
    cli = compose(profile)
    dump = run(cli + ["postgres", "sh", "-ec", DUMP])
    documents = run(cli + ["backend", "tar", "-cf", "-", "-C", "/app/storage", "."])
    if len(dump) + len(documents) > LIMIT:
        raise RuntimeError("La operación supera el límite de respaldo local")
    # A backup is only published after the dump and documents have been validated together.
    restored = restore_scratch(dump, documents)
    payload = BytesIO()
    with ZipFile(payload, "w", ZIP_DEFLATED) as archive:
        archive.writestr("database.dump", dump)
        archive.writestr("documents.tar", documents)
    nonce = urandom(12)
    encrypted = aad(profile) + nonce + cipher(profile).encrypt(nonce, payload.getvalue(), aad(profile))
    directory = ROOT / ".local/backups" / profile
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = directory / f"{stamp}-{uuid4().hex[:8]}.ausubel-aes"
    with NamedTemporaryFile(dir=directory) as stream:
        stream.write(encrypted)
        stream.flush()
        fsync(stream.fileno())
        link(stream.name, path)
    print(json.dumps({"profile": profile, "backup": str(path.relative_to(ROOT)), **restored}, ensure_ascii=False))
    return path


def verify(profile: str, path: Path) -> dict:
    data = path.read_bytes() if path.stat().st_size <= LIMIT + 2**20 else b""
    marker = aad(profile)
    if not data.startswith(marker):
        raise RuntimeError("La copia no pertenece al perfil solicitado")
    start = len(marker)
    payload = cipher(profile).decrypt(data[start:start+12], data[start+12:], marker)
    with ZipFile(BytesIO(payload)) as archive:
        if set(archive.namelist()) != {"database.dump", "documents.tar"}:
            raise RuntimeError("Contenido de copia inesperado")
        restored = restore_scratch(archive.read("database.dump"), archive.read("documents.tar"))
    return {"profile": profile, **restored}


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["demo", "institutional"])
    parser.add_argument("action", choices=["create", "verify"])
    parser.add_argument("path", type=Path, nargs="?")
    args = parser.parse_args()
    if (args.action == "verify") != bool(args.path):
        parser.error("Indica la ruta de la copia únicamente al verificar")
    try:
        if args.action == "create":
            create(args.profile)
        else:
            print(json.dumps(verify(args.profile, args.path), ensure_ascii=False))
    except (InvalidTag, OSError, RuntimeError) as error:
        parser.exit(1, f"Verificación o respaldo no completado. {error if isinstance(error, RuntimeError) else 'Revisa la integridad de la copia y la clave local.'}\n")


if __name__ == "__main__":
    main()

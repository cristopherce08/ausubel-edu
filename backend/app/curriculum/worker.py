from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import logging
from pathlib import Path
from time import perf_counter, sleep
from uuid import UUID, uuid5

import httpx
from sqlalchemy import delete, select, text, update
from sqlalchemy.orm import Session

from app.academics.models import GradeSubject
from app.auth import models as auth_models  # Registers account foreign keys before ORM writes.
from app.config import get_settings
from app.curriculum.clients import ServiceError, VectorClients, elapsed
from app.curriculum.documents import DocumentError, fragment_blocks, records
from app.curriculum.jobs import storage_path
from app.curriculum.models import Fragment, Material, MaterialVersion
from app.db import engine


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("curriculum-worker")
logging.getLogger("httpx").setLevel(logging.WARNING)
HEARTBEAT = Path("/tmp/ausubel-worker-heartbeat")


@dataclass(frozen=True)
class Claim:
    id: UUID
    token: UUID


def claim_job() -> Claim | None:
    with Session(engine) as db, db.begin():
        job = db.scalar(select(MaterialVersion).where(
            MaterialVersion.technical == "queued", MaterialVersion.available_at <= datetime.now(UTC),
        ).order_by(MaterialVersion.available_at, MaterialVersion.id).limit(1).with_for_update(skip_locked=True))
        if not job:
            return None
        job.technical = "running"
        job.attempts += 1
        return Claim(job.id, job.job_token)


def process(claim: Claim, clients: VectorClients) -> None:
    settings = get_settings()
    with Session(engine) as db:
        version = db.get(MaterialVersion, claim.id)
        if not version or version.job_token != claim.token or version.technical != "running":
            return
        material = db.get(Material, version.material_id)
        context = db.get(GradeSubject, material.grade_subject_id)
        db.expunge_all()

    updates: dict = {}
    fragments: list[Fragment] | None = None
    if version.operation == "extract":
        start = perf_counter()
        content = storage_path(version.id, version.suffix).read_bytes()
        if sha256(content).hexdigest() != version.sha256:
            raise DocumentError("file_integrity")
        try:
            paragraphs = records(content, version.suffix)
        except DocumentError:
            raise
        except Exception:
            raise DocumentError("extraction_failed") from None
        updates = {"paragraphs": paragraphs, "extraction_ms": elapsed(start), "approval": "pending", "technical": "extracted"}
    elif version.operation == "remove":
        start = perf_counter()
        if version.collection:
            clients.remove(version.collection, version.id)
        updates = {"technical": "removed", "indexing_ms": elapsed(start), "fragment_count": 0}
    else:
        if version.approval != "approved" or not version.paragraphs:
            raise DocumentError("missing_approval_or_text")
        collection = clients.collection()
        state = clients.state()
        parts = fragment_blocks(version.paragraphs, settings.rag_chunk_tokens, settings.rag_overlap_tokens)
        if not 0 < len(parts) <= 300:
            raise DocumentError("fragment_limit")
        fragments = [Fragment(
            id=uuid5(version.id, f"{claim.token}:{index}"), version_id=version.id,
            position=index, reference=part.reference, content=part.content,
        ) for index, part in enumerate(parts, 1)]
        embedding_ms = 0
        indexing_ms = 0
        for offset in range(0, len(fragments), 8):
            HEARTBEAT.touch()
            batch = fragments[offset:offset + 8]
            start = perf_counter()
            vectors = clients.embed([fragment.content for fragment in batch])
            embedding_ms += elapsed(start)
            start = perf_counter()
            if offset == 0:
                clients.ensure_collection(collection, len(vectors[0]))
                # Persist the destination before the first write so a retry can clean partial batches.
                with Session(engine) as db, db.begin():
                    current = db.scalar(select(MaterialVersion).where(MaterialVersion.id == version.id).with_for_update())
                    if current.job_token != claim.token or current.technical != "running":
                        return
                    current.collection = collection
                if version.collection and version.collection != collection:
                    clients.remove(version.collection, version.id)
                clients.remove(collection, version.id)
            payload = {
                "institution": "iep-david-paul-ausubel", "environment": settings.app_profile,
                "document_id": str(material.id), "version_id": str(version.id), "version": version.number,
                "grade_id": str(context.grade_id), "subject_id": str(context.subject_id),
                "grade_subject_id": str(context.id), "unit_id": str(material.unit_id),
                "topic_id": str(material.topic_id) if material.topic_id else None,
            }
            clients.upsert(collection, [{
                "id": str(fragment.id), "vector": vector,
                "payload": {**payload, "fragment_id": str(fragment.id), "reference": fragment.reference},
            } for fragment, vector in zip(batch, vectors, strict=True)])
            clients.verify(collection, [str(fragment.id) for fragment in batch])
            indexing_ms += elapsed(start)
        updates = {
            "technical": "indexed", "fragment_count": len(fragments), "model_state": state,
            "collection": collection, "embedding_ms": embedding_ms, "indexing_ms": indexing_ms,
        }

    with Session(engine) as db, db.begin():
        current = db.scalar(select(MaterialVersion).where(MaterialVersion.id == claim.id).with_for_update())
        if current.job_token != claim.token or current.technical != "running":
            return
        if fragments is not None or version.operation == "remove":
            db.execute(delete(Fragment).where(Fragment.version_id == claim.id))
        if fragments:
            db.add_all(fragments)
        for key, value in updates.items():
            setattr(current, key, value)
        current.error = None
    log.info("Documento %s · %s", claim.id, updates["technical"])


def handle_failure(claim: Claim, code: str, retryable: bool) -> None:
    with Session(engine) as db, db.begin():
        job = db.scalar(select(MaterialVersion).where(MaterialVersion.id == claim.id).with_for_update())
        if not job or job.job_token != claim.token or job.technical != "running":
            return
        job.error = code
        if retryable and job.attempts < 3:
            job.technical = "queued"
            job.available_at = datetime.now(UTC) + timedelta(seconds=3 * job.attempts)
        else:
            job.technical = "error"
    log.warning("Documento %s · %s", claim.id, code)


def work() -> None:
    with engine.connect() as lock, httpx.Client(timeout=45, trust_env=False) as http:
        if not lock.scalar(text("SELECT pg_try_advisory_lock(30519, 2)")):
            raise RuntimeError("Ya existe un trabajador local")
        lock.commit()
        with Session(engine) as db, db.begin():
            db.execute(update(MaterialVersion).where(
                MaterialVersion.technical == "running", MaterialVersion.attempts >= 3,
            ).values(technical="error", error="processing_interrupted"))
            db.execute(update(MaterialVersion).where(
                MaterialVersion.technical == "running", MaterialVersion.attempts < 3,
            ).values(
                technical="queued", available_at=datetime.now(UTC),
            ))
        clients = VectorClients(http)
        while True:
            # Check the advisory lock connection before claiming the next job.
            lock.execute(text("SELECT 1"))
            lock.commit()
            HEARTBEAT.touch()
            job = claim_job()
            if job is None:
                sleep(1)
                continue
            try:
                process(job, clients)
            except DocumentError as error:
                handle_failure(job, str(error), False)
            except ServiceError as error:
                handle_failure(job, str(error), True)
            except OSError:
                handle_failure(job, "private_file_unavailable", True)
            except Exception:
                handle_failure(job, "processing_failed", True)


if __name__ == "__main__":
    work()

from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.academics.access import contexts, require_context
from app.auth.dependencies import Config, CurrentUser, Database, check_origin, require_permission
from app.auth.models import AuditEvent, UserAccount
from app.curriculum.documents import MIME, DocumentError, safe_file
from app.curriculum.jobs import enqueue, storage_path
from app.curriculum.models import Material, MaterialVersion


router = APIRouter(prefix="/library", tags=["Biblioteca curricular"])
Teacher = Annotated[UserAccount, Depends(require_permission("library:review"))]
Maintainer = Annotated[UserAccount, Depends(require_permission("library:maintain"))]
origin = [Depends(check_origin)]


class MaterialView(BaseModel):
    document_id: UUID
    version_id: UUID
    version: int
    title: str
    description: str
    provenance: str
    grade_subject_id: UUID
    unit_id: UUID
    topic_id: UUID | None
    uploaded_at: datetime
    filename: str
    sha256: str
    size_bytes: int
    approval: str
    technical: str
    attempts: int
    error: str | None
    fragment_count: int
    extraction_ms: int | None
    embedding_ms: int | None
    indexing_ms: int | None
    model_state: str | None
    uploaded_by_code: str
    approved_by_code: str | None
    approved_at: datetime | None


class ParagraphView(BaseModel):
    reference: str
    text: str


def view(db: Database, material: Material, version: MaterialVersion) -> MaterialView:
    uploader = db.get(UserAccount, version.uploaded_by)
    reviewer = db.get(UserAccount, version.approved_by) if version.approved_by else None
    return MaterialView(
        document_id=material.id, version_id=version.id, version=version.number, title=material.title,
        description=material.description, provenance=material.provenance, grade_subject_id=material.grade_subject_id,
        unit_id=material.unit_id, topic_id=material.topic_id, uploaded_at=version.uploaded_at,
        filename=version.filename, sha256=version.sha256, size_bytes=version.size_bytes, approval=version.approval,
        technical=version.technical, attempts=version.attempts, error=version.error, fragment_count=version.fragment_count,
        extraction_ms=version.extraction_ms, embedding_ms=version.embedding_ms, indexing_ms=version.indexing_ms,
        model_state=version.model_state, uploaded_by_code=uploader.code,
        approved_by_code=reviewer.code if reviewer else None, approved_at=version.approved_at,
    )


@router.get("/materials")
def list_materials(
    db: Database, actor: CurrentUser, grade_subject_id: UUID | None = None, unit_id: UUID | None = None,
    topic_id: UUID | None = None,
) -> list[MaterialView]:
    permitted = contexts(db, actor)
    if grade_subject_id:
        permitted = [require_context(db, actor, grade_subject_id, unit_id, topic_id)]
    elif unit_id or topic_id:
        raise HTTPException(422, "Selecciona el alcance curricular")
    valid_units = {unit.id for item in permitted for unit in item.units}
    valid_topics = {topic.id for item in permitted for unit in item.units for topic in unit.topics}
    query = (
        select(Material, MaterialVersion).join(MaterialVersion)
        .where(Material.unit_id.in_(valid_units), (Material.topic_id.is_(None) | Material.topic_id.in_(valid_topics)))
        .order_by(Material.title, MaterialVersion.number.desc())
    )
    if actor.role_key == "student":
        query = query.where(MaterialVersion.approval == "approved")
    if unit_id:
        query = query.where(Material.unit_id == unit_id)
    if topic_id:
        query = query.where(Material.topic_id == topic_id)
    return [view(db, material, version) for material, version in db.execute(query)]


def accessible_version(
    db: Database, actor: UserAccount, version_id: UUID, lock: bool = False,
) -> tuple[Material, MaterialVersion]:
    version = db.get(MaterialVersion, version_id)
    if not version:
        raise HTTPException(404, "Documento no disponible")
    material = db.get(Material, version.material_id)
    try:
        require_context(db, actor, material.grade_subject_id, material.unit_id, material.topic_id)
    except HTTPException:
        raise HTTPException(404, "Documento no disponible") from None
    if actor.role_key == "student" and version.approval != "approved":
        raise HTTPException(404, "Documento no disponible")
    if lock:
        db.execute(select(Material.id).where(Material.id == material.id).with_for_update())
        db.refresh(version, with_for_update=True)
    return material, version


@router.post("/upload", status_code=201, dependencies=origin)
def upload(
    db: Database, actor: Teacher, settings: Config,
    file: Annotated[UploadFile, File()],
    grade_subject_id: Annotated[UUID, Form()], unit_id: Annotated[UUID, Form()],
    title: Annotated[str, Form(min_length=1, max_length=160)], description: Annotated[str, Form(min_length=1, max_length=1500)],
    provenance: Annotated[str, Form(min_length=1, max_length=160)],
    topic_id: Annotated[UUID | None, Form()] = None, document_id: Annotated[UUID | None, Form()] = None,
) -> MaterialView:
    require_context(db, actor, grade_subject_id, unit_id, topic_id)
    if not all(value.strip() for value in (title, description, provenance)):
        raise HTTPException(422, "Completa título, descripción y procedencia")
    content = file.file.read(settings.document_max_bytes + 1)
    if len(content) > settings.document_max_bytes:
        raise HTTPException(413, "El archivo supera el tamaño permitido")
    try:
        filename, suffix = safe_file(file.filename or "", file.content_type or "", content)
    except DocumentError as error:
        raise HTTPException(422, f"Archivo rechazado ({error})") from None

    checksum = sha256(content).hexdigest()
    if db.scalar(select(MaterialVersion.id).where(MaterialVersion.sha256 == checksum)):
        raise HTTPException(409, "Ya existe una versión con el mismo contenido")
    if document_id:
        material = db.scalar(select(Material).where(Material.id == document_id).with_for_update())
        if not material or (material.grade_subject_id, material.unit_id, material.topic_id) != (grade_subject_id, unit_id, topic_id):
            raise HTTPException(404, "Documento no disponible en este contexto")
        number = 1 + (db.scalar(select(func.max(MaterialVersion.number)).where(MaterialVersion.material_id == document_id)) or 0)
    else:
        material = Material(
            grade_subject_id=grade_subject_id, unit_id=unit_id, topic_id=topic_id, title=title.strip(),
            description=description.strip(), provenance=provenance.strip(),
        )
        db.add(material)
        db.flush()
        number = 1

    version = MaterialVersion(
        id=uuid4(), material_id=material.id, number=number, uploaded_by=actor.id, filename=filename,
        suffix=suffix, size_bytes=len(content), sha256=checksum,
    )
    path = storage_path(version.id, suffix)
    try:
        with path.open("xb") as stream:
            stream.write(content)
        db.add(version)
        db.add(AuditEvent(event="library.uploaded", actor_id=actor.id))
        db.commit()
    except IntegrityError:
        path.unlink(missing_ok=True)
        raise HTTPException(409, "Ya existe una versión con el mismo contenido") from None
    except OSError:
        path.unlink(missing_ok=True)
        raise HTTPException(503, "Almacenamiento documental no disponible") from None
    return view(db, material, version)


@router.get("/versions/{version_id}")
def version_detail(version_id: UUID, db: Database, actor: CurrentUser) -> MaterialView:
    material, version = accessible_version(db, actor, version_id)
    return view(db, material, version)


@router.get("/versions/{version_id}/file", response_class=FileResponse)
def download(version_id: UUID, db: Database, actor: CurrentUser) -> FileResponse:
    _material, version = accessible_version(db, actor, version_id)
    path = storage_path(version.id, version.suffix)
    if not path.is_file():
        raise HTTPException(404, "Archivo privado no disponible")
    return FileResponse(path, filename=version.filename, media_type=MIME[version.suffix])


@router.get("/versions/{version_id}/text")
def review_text(version_id: UUID, db: Database, actor: Maintainer) -> list[ParagraphView]:
    _material, version = accessible_version(db, actor, version_id)
    return [ParagraphView(**item) for item in version.paragraphs or []]


@router.post("/versions/{version_id}/approve", dependencies=origin)
def approve(version_id: UUID, db: Database, actor: Teacher) -> MaterialView:
    material, version = accessible_version(db, actor, version_id, lock=True)
    if version.approval != "pending" or version.technical != "extracted":
        raise HTTPException(409, "La revisión requiere extracción completa y estado pendiente")
    older = db.scalars(select(MaterialVersion).where(
        MaterialVersion.material_id == material.id, MaterialVersion.approval == "approved"
    ).with_for_update()).all()
    if any(item.number > version.number for item in older):
        raise HTTPException(409, "Ya existe una versión posterior aprobada")
    for item in older:
        item.approval = "archived"
        enqueue(item, "remove")
    version.approval = "approved"
    version.approved_by = actor.id
    version.approved_at = datetime.now(UTC)
    enqueue(version, "index")
    db.add(AuditEvent(event="library.approved", actor_id=actor.id))
    db.commit()
    return view(db, material, version)


@router.post("/versions/{version_id}/{action}", dependencies=origin)
def process_version(
    version_id: UUID, action: Literal["archive", "reindex", "retry"], db: Database, actor: Maintainer,
) -> MaterialView:
    material, version = accessible_version(db, actor, version_id, lock=True)
    if action == "archive" and version.approval != "archived":
        version.approval = "archived"
        enqueue(version, "remove")
    elif action == "reindex" and version.approval == "approved" and version.technical in {"indexed", "error"}:
        enqueue(version, "index")
    elif action == "retry" and version.technical == "error":
        enqueue(version, version.operation)
    else:
        raise HTTPException(409, "La acción no está disponible en el estado actual")
    db.add(AuditEvent(event=f"library.{action}", actor_id=actor.id))
    db.commit()
    return view(db, material, version)

from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
import httpx
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select

from app.academics.access import require_context
from app.auth.dependencies import Config, Database, check_origin, require_permission
from app.auth.models import UserAccount
from app.curriculum.clients import ServiceError, VectorClients, elapsed
from app.curriculum.models import Fragment, Material, MaterialVersion, RetrievalMetric


router = APIRouter(prefix="/rag", tags=["Laboratorio RAG"])
Operator = Annotated[UserAccount, Depends(require_permission("rag:lab"))]


class SearchInput(BaseModel):
    grade_subject_id: UUID
    unit_id: UUID | None = None
    topic_id: UUID | None = None
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    limit: int = Field(default=5, ge=1, le=10)


class SearchResult(BaseModel):
    document_id: UUID
    version_id: UUID
    fragment_id: UUID
    title: str
    version: int
    fragment: str
    reference: str
    score: float


class SearchResponse(BaseModel):
    status: Literal["evidence", "insufficient_knowledge"]
    results: list[SearchResult]
    model_state: str
    embedding_ms: int
    retrieval_ms: int
    total_ms: int
    threshold: float
    qdrant_ms: int = 0
    verification_ms: int = 0


def eligible_versions(data: SearchInput, collection: str, unit_ids: list[UUID], topic_ids: list[UUID]):
    filters = [
        Material.grade_subject_id == data.grade_subject_id, Material.unit_id.in_(unit_ids),
        Material.topic_id.is_(None) | Material.topic_id.in_(topic_ids),
        MaterialVersion.approval == "approved", MaterialVersion.technical == "indexed",
        MaterialVersion.collection == collection,
    ]
    if data.unit_id:
        filters.append(Material.unit_id == data.unit_id)
    if data.topic_id:
        filters.append(Material.topic_id == data.topic_id)
    return filters


@router.post("/search", dependencies=[Depends(check_origin)])
def semantic_search(data: SearchInput, db: Database, actor: Operator, settings: Config) -> SearchResponse:
    return retrieve(data, db, actor, settings, record_metrics=True)


def retrieve(
    data: SearchInput, db: Database, actor: UserAccount, settings: Config, *,
    record_metrics: bool = False, timeout: float = 30,
) -> SearchResponse:
    total_start = perf_counter()
    context = require_context(db, actor, data.grade_subject_id, data.unit_id, data.topic_id)
    unit_ids = [item.id for item in context.units]
    topic_ids = [topic.id for item in context.units for topic in item.topics]
    results: list[SearchResult] = []
    state = "not_run"
    embedding_ms = retrieval_ms = 0
    qdrant_ms = verification_ms = 0
    error_code = None
    try:
        with httpx.Client(timeout=timeout, trust_env=False) as http:
            clients = VectorClients(http)
            collection = clients.collection()
            active = eligible_versions(data, collection, unit_ids, topic_ids)
            version_ids = db.scalars(select(MaterialVersion.id).join(Material).where(*active)).all()
            if version_ids:
                state = clients.state()
                embedding_start = perf_counter()
                vector = clients.embed([data.query], use_cache=not record_metrics and state == "warm")[0]
                embedding_ms = elapsed(embedding_start)
                start = perf_counter()
                filters = [
                    {"key": "institution", "match": {"value": "iep-david-paul-ausubel"}},
                    {"key": "environment", "match": {"value": settings.app_profile}},
                    {"key": "grade_subject_id", "match": {"value": str(data.grade_subject_id)}},
                    {"key": "version_id", "match": {"any": [str(key) for key in version_ids]}},
                ]
                for key in ("unit_id", "topic_id"):
                    if value := getattr(data, key):
                        filters.append({"key": key, "match": {"value": str(value)}})
                qdrant_start = perf_counter()
                points = clients.query(collection, vector, filters, data.limit * 3)
                qdrant_ms = elapsed(qdrant_start)
                verification_start = perf_counter()
                identifiers = [UUID(item["id"]) for item in points]
                # PostgreSQL gates the result again after the network calls.
                current_context = require_context(db, actor, data.grade_subject_id, data.unit_id, data.topic_id)
                active = eligible_versions(data, collection, [unit.id for unit in current_context.units], [
                    topic.id for unit in current_context.units for topic in unit.topics
                ])
                eligible = {fragment.id: (fragment, version, material) for fragment, version, material in db.execute(
                    select(Fragment, MaterialVersion, Material).select_from(Fragment)
                    .join(MaterialVersion, MaterialVersion.id == Fragment.version_id)
                    .join(Material, Material.id == MaterialVersion.material_id)
                    .where(Fragment.id.in_(identifiers), *active)
                )}
                for item in sorted(points, key=lambda point: point["score"], reverse=True):
                    match = eligible.get(UUID(item["id"]))
                    if match and item["score"] >= settings.rag_min_score:
                        fragment, version, material = match
                        results.append(SearchResult(
                            document_id=material.id, version_id=version.id, fragment_id=fragment.id,
                            title=material.title, version=version.number, fragment=fragment.content,
                            reference=fragment.reference, score=item["score"],
                        ))
                        if len(results) == data.limit:
                            break
                retrieval_ms = elapsed(start)
                verification_ms = elapsed(verification_start)
    except (ServiceError, ValueError, TypeError, KeyError):
        error_code = "semantic_service_unavailable"

    total_ms = elapsed(total_start)
    if record_metrics:
        db.add(RetrievalMetric(
            grade_subject_id=data.grade_subject_id, model_state=state, result_count=len(results),
            embedding_ms=embedding_ms, retrieval_ms=retrieval_ms, total_ms=total_ms, error=error_code,
        ))
        db.commit()
    if error_code:
        raise HTTPException(503, "La recuperación semántica local no está disponible")
    return SearchResponse(
        status="evidence" if results else "insufficient_knowledge", results=results,
        model_state=state, embedding_ms=embedding_ms, retrieval_ms=retrieval_ms, total_ms=total_ms,
        threshold=settings.rag_min_score,
        qdrant_ms=qdrant_ms, verification_ms=verification_ms,
    )

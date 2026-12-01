import asyncio
from time import perf_counter

from fastapi import APIRouter, Depends, Response
import httpx
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.auth.dependencies import Config, Database, check_origin, require_permission
from app.auth.models import AuditEvent, UserAccount
from app.db import engine
from app.tutor.routes import inference_queue
from app.tutor.warmup import inspect_runtime, run_preheat


router = APIRouter(prefix="/health", tags=["Estado local"])


class ServiceCheck(BaseModel):
    available: bool
    latency_ms: float


class Readiness(BaseModel):
    ready: bool


def postgres_check() -> ServiceCheck:
    start = perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            available = True
    except SQLAlchemyError:
        available = False
    return measured(available, start)


def measured(available: bool, start: float) -> ServiceCheck:
    return ServiceCheck(available=available, latency_ms=round((perf_counter() - start) * 1000, 2))


async def qdrant_check(client: httpx.AsyncClient, url: str) -> ServiceCheck:
    start = perf_counter()
    try:
        response = await client.get(f"{url}/readyz")
        available = response.status_code == 200
    except httpx.HTTPError:
        available = False
    return measured(available, start)


async def ollama_check(client: httpx.AsyncClient, settings: Config) -> tuple[ServiceCheck, ServiceCheck]:
    start = perf_counter()
    try:
        response = await client.get(f"{settings.ollama_url.rstrip('/')}/api/tags")
        response.raise_for_status()
        models = response.json()["models"]
        names = {model["name"] for model in models}
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return measured(False, start), measured(False, start)

    required = {name if ":" in name else f"{name}:latest" for name in (
        settings.ollama_chat_model, settings.ollama_embed_model
    )}
    return measured(True, start), measured(required <= names, start)


async def collect_services(settings: Config) -> dict[str, ServiceCheck]:
    async with httpx.AsyncClient(timeout=settings.service_timeout_seconds, trust_env=False) as client:
        postgres, qdrant, (ollama, models) = await asyncio.gather(
            run_in_threadpool(postgres_check),
            qdrant_check(client, settings.qdrant_url),
            ollama_check(client, settings),
        )
    return {"postgres": postgres, "qdrant": qdrant, "ollama": ollama, "models": models}


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/ready", responses={503: {"model": Readiness}})
async def ready(settings: Config, response: Response) -> Readiness:
    services = await collect_services(settings)
    all_ready = all(check.available for check in services.values())
    response.status_code = 200 if all_ready else 503
    return Readiness(ready=all_ready)


@router.get("/services", dependencies=[Depends(require_permission("services:read"))])
async def services(settings: Config) -> dict[str, ServiceCheck]:
    return await collect_services(settings)


@router.get("/tutor", dependencies=[Depends(require_permission("services:read"))])
async def tutor_runtime(settings: Config) -> dict:
    async with httpx.AsyncClient(timeout=settings.service_timeout_seconds, trust_env=False) as client:
        _, _, runtime = await inspect_runtime(client, settings, inference_queue)
    return runtime


@router.post("/preheat", dependencies=[Depends(require_permission("services:read")), Depends(check_origin)])
async def admin_preheat(
    settings: Config, db: Database,
    actor: UserAccount = Depends(require_permission("services:read")),
) -> dict:
    try:
        result = await run_preheat(settings, inference_queue, actor.id)
    except Exception:
        db.add(AuditEvent(event="tutor.preheat_failed", actor_id=actor.id))
        db.commit()
        raise
    db.add(AuditEvent(event="tutor.preheat", actor_id=actor.id))
    db.commit()
    return result

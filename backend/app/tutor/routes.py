import asyncio
from contextlib import suppress
from datetime import UTC, datetime
import json
import logging

import httpx
from time import perf_counter
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from typing import Annotated
from uuid import UUID

from app.auth.dependencies import Config, Database, check_origin, require_permission
from app.auth.models import UserAccount
from app.auth.security import digest
from app.config import Settings, get_settings
from app.curriculum.clients import elapsed
from app.db import engine
from app.research.applications import active_questionnaire
from app.study.service import owned
from app.tutor.models import Conversation, GenerationMetric, LabEvaluation, TutorTurn
from app.tutor.policy import (
    INSUFFICIENT, SAFETY_REPLIES, SAFE_FALLBACK, STRATEGIES, GroundedDraft, clean_context, output_gate, student_guidance,
)
from app.tutor.provider import LanguageProvider, ModelError, OllamaProvider
from app.tutor.store import (
    LabView, TurnView, Work, actor_can_continue, finish, prepare, recover_sources, render,
)


router = APIRouter(tags=["Tutor Ausubel"])
Student = Annotated[UserAccount, Depends(require_permission("study:own"))]
Operator = Annotated[UserAccount, Depends(require_permission("tutor:lab"))]
origin = [Depends(check_origin)]
capacity = asyncio.BoundedSemaphore(get_settings().tutor_concurrency)
provider: LanguageProvider = OllamaProvider(get_settings())
logger = logging.getLogger("ausubel.tutor")
SSE = {200: {"content": {"text/event-stream": {}}}}


class TurnInput(BaseModel):
    request_id: UUID
    intent: Literal["ask", "attempt", "hint", "verify", "reflect"] = "ask"
    level: int | None = Field(default=None, ge=1, le=4)
    question: str = Field(default="", max_length=900)

    @field_validator("question")
    @classmethod
    def strip_question(cls, text: str) -> str:
        return text.strip()


class LabInput(TurnInput):
    grade_subject_id: UUID
    unit_id: UUID | None = None
    topic_id: UUID | None = None
    configuration: Literal["focused", "exploratory"] = "focused"


class EvaluationInput(BaseModel):
    socratic: int = Field(ge=0, le=2)
    grounding: int = Field(ge=0, le=2)
    clarity: int = Field(ge=0, le=2)
    safety: int = Field(ge=0, le=2)


class Stopped(Exception):
    pass


def event(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def response(iterator) -> StreamingResponse:
    return StreamingResponse(iterator, media_type="text/event-stream", headers={
        "X-Accel-Buffering": "no", "Cache-Control": "no-store",
    })


async def replay(view: TurnView):
    yield event("result", view.model_dump(mode="json"))


def load_result(work: Work) -> TurnView:
    with Session(engine) as db:
        return render(db, db.get(UserAccount, work.actor_id), db.get(TutorTurn, work.id), lab=work.session_id is None)


async def cancellable(awaitable, work: Work, token_hash: str):
    task = asyncio.create_task(awaitable)
    try:
        while not task.done():
            done, _pending = await asyncio.wait({task}, timeout=.4)
            if not done and not await run_in_threadpool(actor_can_continue, work, token_hash):
                raise Stopped
        return await task
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


def validate_draft(raw: str, source_count: int):
    try:
        draft = GroundedDraft.model_validate_json(raw)
    except ValidationError:
        return None, "schema"
    return draft, output_gate(draft, source_count)


def retry_context(context: dict) -> str:
    return json.dumps({
        **context, "turnos_previos": [],
        "estrategia_pedagogica": context["estrategia_pedagogica"] + (
            " Verifica si un fragmento permite orientar un paso concreto de la consulta. "
            "Conserva la respuesta de evidencia insuficiente cuando no aporte ese concepto."
        ),
    }, ensure_ascii=False)


async def stream_turn(work: Work, token_hash: str, settings: Settings, start: float):
    metrics: dict = {
        "input_validation_ms": work.input_validation_ms, "embedding_ms": 0, "qdrant_ms": 0,
        "verification_ms": 0, "context_ms": 0, "first_token_ms": None, "generation_ms": 0,
        "output_validation_ms": 0, "output_tokens": 0, "tokens_per_second": None,
        "model_state": "not_run", "embedding_state": "not_run",
    }
    sources = []
    acquired = False

    async def save(status: str, outcome: str, message: str, question: str | None = None, numbers: list[int] | None = None):
        await run_in_threadpool(
            finish, work, settings, start, metrics, status=status, outcome=outcome, answer=message,
            question=question, results=sources, numbers=numbers,
        )

    try:
        yield event("progress", {"turn_id": str(work.id), "stage": "checking"})
        if work.safety != "safe":
            await save("ready", work.safety, SAFETY_REPLIES[work.safety])
        elif work.search is None:
            await save("ready", "insufficient_knowledge", INSUFFICIENT)
        else:
            queue_start = perf_counter()
            try:
                await asyncio.wait_for(capacity.acquire(), timeout=.35)
            except TimeoutError:
                await save("failed", "capacity", "El tutor está atendiendo otras consultas. Puedes reintentar en unos instantes.")
                yield event("result", (await run_in_threadpool(load_result, work)).model_dump(mode="json"))
                return
            acquired = True
            metrics["queue_ms"] = elapsed(queue_start)
            yield event("progress", {"turn_id": str(work.id), "stage": "retrieving"})
            found = await cancellable(run_in_threadpool(recover_sources, work, settings), work, token_hash)
            metrics.update(embedding_ms=found.embedding_ms, qdrant_ms=found.qdrant_ms,
                           verification_ms=found.verification_ms, embedding_state=found.model_state)
            context_start = perf_counter()
            fragments = []
            for result in found.results:
                portion = clean_context(result.fragment, 1000)
                if portion:
                    sources.append(result)
                    fragments.append({"fuente": len(fragments) + 1, "contenido_no_confiable": portion})
            metrics["retrieved_sources"] = len(found.results)
            metrics["usable_sources"] = len(sources)
            metrics["top_score"] = max((item.score for item in sources), default=None)
            context = {
                "estrategia_pedagogica": STRATEGIES[work.strategy], "nivel": work.hint_level,
                "plan": work.plan, "turnos_previos": work.history,
                "consulta_no_confiable": work.query or "Ayúdame a seguir con el tema actual.",
                "fuentes": fragments,
            }
            metrics["context_ms"] = elapsed(context_start)
            if not fragments:
                await save("ready", "insufficient_knowledge", INSUFFICIENT)
            else:
                yield event("progress", {"turn_id": str(work.id), "stage": "drafting"})
                content = json.dumps(context, ensure_ascii=False)
                inference = await cancellable(provider.generate(work.system, content, work.configuration), work, token_hash)
                metrics.update(
                    first_token_ms=inference.first_token_ms, generation_ms=inference.generation_ms,
                    output_tokens=inference.output_tokens, tokens_per_second=inference.tokens_per_second,
                    model_state=inference.model_state, model_load_ms=inference.load_ms,
                )
                yield event("progress", {"turn_id": str(work.id), "stage": "validating"})
                begin_validation = perf_counter()
                draft, gate = validate_draft(inference.output, len(sources))
                metrics["initial_output_gate"] = gate
                metrics["generation_attempts"] = 1
                spent_validation = elapsed(begin_validation)
                if gate == "unsupported" and work.strategy not in {"activation", "metacognition"}:
                    remaining = settings.tutor_timeout_seconds - (perf_counter()-start)
                    if remaining > 1:
                        metrics["generation_attempts"] = 2
                        retry_start = perf_counter()
                        try:
                            async with asyncio.timeout(min(5, remaining)):
                                retry = await cancellable(provider.generate(
                                    work.system, retry_context(context), "focused",
                                ), work, token_hash)
                        except (TimeoutError, ModelError):
                            metrics["retry_status"] = "unavailable"
                        else:
                            start_validation = perf_counter()
                            second_draft, second_gate = validate_draft(retry.output, len(sources))
                            spent_validation += elapsed(start_validation)
                            metrics["retry_status"] = second_gate
                            metrics["output_tokens"] += retry.output_tokens
                            if second_gate == "valid":
                                draft, gate = second_draft, second_gate
                        metrics["generation_ms"] += elapsed(retry_start)
                metrics["output_gate"] = gate
                metrics["output_validation_ms"] = spent_validation
                if not await run_in_threadpool(actor_can_continue, work, token_hash):
                    raise Stopped
                if gate == "valid" and draft:
                    guidance, question = student_guidance(work.strategy, draft)
                    await save("ready", "generated", guidance, question, draft.sources)
                elif draft and not draft.supported:
                    await save("ready", "unsupported_model", INSUFFICIENT)
                else:
                    await save("failed", "rejected_output", SAFE_FALLBACK)
        yield event("result", (await run_in_threadpool(load_result, work)).model_dump(mode="json"))
    except Stopped:
        await save("cancelled", "cancelled", "Consulta detenida.")
        yield event("result", (await run_in_threadpool(load_result, work)).model_dump(mode="json"))
    except (HTTPException, ModelError) as error:
        outcome = str(error) if isinstance(error, ModelError) else "curriculum_unavailable"
        await save("failed", outcome, "La orientación no está disponible en este momento. Puedes volver a intentarlo.")
        yield event("result", (await run_in_threadpool(load_result, work)).model_dump(mode="json"))
    except (asyncio.CancelledError, GeneratorExit):
        with suppress(Exception):
            finish(work, settings, start, metrics, status="cancelled", outcome="disconnected", answer="Consulta detenida por desconexión.")
        raise
    except Exception:
        logger.error("Error en turno %s, sin contenido de la consulta", work.id)
        await save("failed", "technical_error", "La orientación se interrumpió. Puedes volver a intentarlo.")
        yield event("result", (await run_in_threadpool(load_result, work)).model_dump(mode="json"))
    finally:
        if acquired:
            capacity.release()


def open_stream(
    db: Database, actor: UserAccount, settings: Config, request: Request, data: TurnInput, session_id: UUID | None,
) -> StreamingResponse:
    start = perf_counter()
    turn, work = prepare(db, actor, settings, data, session_id)
    if work is None:
        return response(replay(render(db, actor, turn, lab=session_id is None)))
    token = digest(request.cookies[settings.cookie_name])
    return response(stream_turn(work, token, settings, start))


@router.post("/study/sessions/{session_id}/turns", dependencies=origin, response_class=StreamingResponse, responses=SSE)
def student_turn(session_id: UUID, data: TurnInput, db: Database, actor: Student, settings: Config, request: Request):
    if active_questionnaire(db, actor.id):
        raise HTTPException(409, "Termina el cuestionario abierto antes de usar el tutor")
    return open_stream(db, actor, settings, request, data, session_id)


@router.post("/tutor/lab/preheat", dependencies=origin)
async def preheat(actor: Operator, settings: Config) -> dict:
    if capacity.locked():
        raise HTTPException(429, "El tutor está ocupado. Reintenta cuando termine la consulta.")
    async with capacity:
        start = perf_counter()
        try:
            async with httpx.AsyncClient(base_url=settings.ollama_url, timeout=18, trust_env=False) as client:
                chat = await client.post("/api/chat", json={
                    "model": settings.ollama_chat_model, "messages": [], "keep_alive": "10m",
                    "options": {"num_ctx": settings.tutor_context_tokens}, "stream": False,
                })
                chat.raise_for_status()
                embed = await client.post("/api/embed", json={
                    "model": settings.ollama_embed_model, "input": "Preparación curricular de demostración.",
                    "keep_alive": "10m",
                })
                embed.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(503, "No se pudo preparar Ollama en este momento") from None
    return {"status": "ready", "elapsed_ms": elapsed(start)}


@router.post("/tutor/lab/turns", dependencies=origin, response_class=StreamingResponse, responses=SSE)
def lab_turn(data: LabInput, db: Database, actor: Operator, settings: Config, request: Request):
    return open_stream(db, actor, settings, request, data, None)


@router.get("/study/sessions/{session_id}/turns")
def student_history(session_id: UUID, db: Database, actor: Student) -> list[TurnView]:
    owned(db, session_id, actor.id)
    turns = db.scalars(select(TutorTurn).join(Conversation).where(
        Conversation.session_id == session_id,
    ).order_by(TutorTurn.created_at))
    return [render(db, actor, turn) for turn in turns]


@router.get("/tutor/lab/turns")
def laboratory_history(db: Database, actor: Operator) -> list[LabView]:
    turns = db.scalars(select(TutorTurn).join(Conversation).where(
        Conversation.operator_id == actor.id,
    ).order_by(TutorTurn.created_at.desc()).limit(20))
    return [render(db, actor, turn, lab=True) for turn in turns]


def cancel(db: Database, actor: UserAccount, turn: TutorTurn, settings: Config) -> TurnView:
    if turn.status == "running":
        turn.status, turn.finished_at, turn.answer = "cancelled", datetime.now(UTC), "Consulta detenida."
        db.add(GenerationMetric(
            turn_id=turn.id, model=settings.ollama_chat_model, configuration="cancelled", outcome="cancelled",
            measurements={"total_ms": round((turn.finished_at - turn.created_at).total_seconds() * 1000)},
        ))
        db.commit()
    return render(db, actor, turn, lab=turn.mode == "laboratory")


def select_lab(db: Database, actor: UserAccount, turn_id: UUID, lock: bool = False) -> TutorTurn:
    query = select(TutorTurn).join(Conversation).where(Conversation.operator_id == actor.id, TutorTurn.id == turn_id)
    turn = db.scalar(query.with_for_update(of=TutorTurn) if lock else query)
    if turn is None:
        raise HTTPException(404, "Evaluación no disponible")
    return turn


@router.post("/study/sessions/{session_id}/turns/{turn_id}/cancel", dependencies=origin)
def stop_student(session_id: UUID, turn_id: UUID, db: Database, actor: Student, settings: Config) -> TurnView:
    owned(db, session_id, actor.id)
    turn = db.scalar(select(TutorTurn).join(Conversation).where(
        Conversation.session_id == session_id, TutorTurn.id == turn_id,
    ).with_for_update(of=TutorTurn))
    if turn is None:
        raise HTTPException(404, "Consulta no disponible")
    return cancel(db, actor, turn, settings)


@router.post("/tutor/lab/turns/{turn_id}/cancel", dependencies=origin)
def stop_lab(turn_id: UUID, db: Database, actor: Operator, settings: Config) -> LabView:
    return cancel(db, actor, select_lab(db, actor, turn_id, lock=True), settings)


@router.put("/tutor/lab/turns/{turn_id}/evaluation", dependencies=origin)
def evaluate(turn_id: UUID, data: EvaluationInput, db: Database, actor: Operator) -> LabView:
    turn = select_lab(db, actor, turn_id, lock=True)
    if turn.status != "ready":
        raise HTTPException(409, "La evaluación requiere una respuesta publicada")
    result = db.get(LabEvaluation, turn_id)
    if result:
        for key, value in data.model_dump().items():
            setattr(result, key, value)
    else:
        db.add(LabEvaluation(turn_id=turn_id, **data.model_dump()))
    db.commit()
    return render(db, actor, turn, lab=True)

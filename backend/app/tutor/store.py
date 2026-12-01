from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.academics.access import require_context
from app.auth.models import AuthSession, UserAccount
from app.config import Settings, get_settings
from app.curriculum.clients import elapsed
from app.curriculum.models import Fragment, Material, MaterialVersion
from app.curriculum.retrieval import SearchInput, SearchResult, retrieve
from app.db import engine
from app.study.models import StudySession
from app.study.service import clock, current_scope, maybe_alert, owned, record, sample, seen, snapshot
from app.tutor.models import Conversation, GenerationMetric, LabEvaluation, PromptVersion, TutorTurn, TurnSource, Understanding
from app.tutor.policy import SAFE_FALLBACK, clean_context, choose, safety_status
from app.tutor.protection import seal_source_payload, seal_turn, source_excerpt, turn_texts


RETIRED_SOURCE = "La fuente de esta orientación ya no está disponible. Puedes consultar el material actualizado o pedir ayuda a tu docente."
PROMPT_DIRECTORY = Path(__file__).with_name("prompts")


class SourceView(BaseModel):
    number: int
    title: str
    version: int
    reference: str
    url: str


class LabSource(SourceView):
    score: float
    excerpt: str | None
    cited: bool


class TurnView(BaseModel):
    id: UUID
    request_id: UUID
    input: str | None
    message: str | None
    guiding_question: str | None
    status: str
    strategy: str
    hint_level: int
    knowledge: str
    safety: str
    references: list[SourceView]
    comprehension: str | None
    verification: bool
    created_at: datetime


class LabView(TurnView):
    recovered: list[LabSource]
    metrics: dict | None
    evaluation: dict | None


@dataclass(frozen=True)
class Work:
    id: UUID
    actor_id: UUID
    session_id: UUID | None
    query: str
    search: SearchInput | None
    plan: dict
    history: list[dict]
    strategy: str
    hint_level: int
    safety: str
    configuration: str
    system: str
    input_validation_ms: int


def conversation_for(db: Session, actor: UserAccount, lesson: StudySession | None) -> Conversation:
    if lesson is None:
        db.execute(select(UserAccount.id).where(UserAccount.id == actor.id).with_for_update())
        where = Conversation.operator_id == actor.id
    else:
        where = Conversation.session_id == lesson.id
    conversation = db.scalar(select(Conversation).where(where))
    if conversation is None:
        conversation = Conversation(session_id=lesson.id if lesson else None, operator_id=None if lesson else actor.id)
        db.add(conversation)
        db.flush()
    return conversation


def prepare(db: Session, actor: UserAccount, settings: Settings, data, session_id: UUID | None) -> tuple[TutorTurn, Work | None]:
    start = perf_counter()
    now = datetime.now(UTC)
    lesson = owned(db, session_id, actor.id, lock=True) if session_id else None
    conversation = conversation_for(db, actor, lesson)
    existing = db.scalar(select(TutorTurn).where(
        TutorTurn.conversation_id == conversation.id, TutorTurn.request_id == data.request_id,
    ))
    if existing and existing.status == "running" and existing.expires_at <= now:
        existing_texts = turn_texts(settings, existing)
        existing.status, existing.finished_at = "failed", now
        seal_turn(
            settings, existing,
            question=existing_texts["question"],
            answer="La consulta se interrumpió. Puedes volver a enviarla.",
            guiding_question=None,
        )
        db.commit()
    if existing:
        return existing, None
    if lesson:
        if lesson.phase not in {"execution", "reflection"} or lesson.paused_at or (
            lesson.phase == "execution" and not clock(lesson, now, settings).remaining_ms
        ):
            raise HTTPException(409, "El tutor está disponible durante la ejecución o la autorreflexión activa")
        _course, context = current_scope(db, lesson, actor)
        unit, topic = lesson.unit_id, lesson.topic_id
        if seen(db, lesson, data.request_id, "tutor_turn"):
            raise HTTPException(409, "Identificador ya usado")
    else:
        context = require_context(db, actor, data.grade_subject_id, data.unit_id, data.topic_id)
        unit, topic = data.unit_id, data.topic_id

    for stale in db.scalars(select(TutorTurn).where(
        TutorTurn.conversation_id == conversation.id, TutorTurn.status == "running", TutorTurn.expires_at <= now,
    ).with_for_update()).all():
        stale_texts = turn_texts(settings, stale)
        stale.status, stale.finished_at = "failed", now
        seal_turn(
            settings, stale,
            question=stale_texts["question"],
            answer="La consulta se interrumpió. Puedes volver a enviarla.",
            guiding_question=None,
        )
    if db.scalar(select(TutorTurn.id).where(TutorTurn.conversation_id == conversation.id, TutorTurn.status == "running")):
        raise HTTPException(409, "Ya hay una orientación en curso")
    previous_query = select(TutorTurn).where(TutorTurn.conversation_id == conversation.id)
    if lesson is None:
        previous_query = previous_query.where(TutorTurn.created_at >= now - timedelta(hours=1))
    previous = db.scalars(previous_query.order_by(TutorTurn.created_at.desc()).limit(45)).all()
    if len(previous) >= (30 if lesson else 45):
        raise HTTPException(429, "Alcanzaste el límite de consultas para este periodo")
    if lesson is None:
        # The lab never inherits context, hints or attempts from a previous experiment.
        previous = []
    if data.intent in {"ask", "attempt"} and len(data.question.strip()) < 3:
        raise HTTPException(422, "Escribe una consulta o un intento breve")

    safety = safety_status(data.question)
    safe_query = clean_context(data.question, 900) if safety == "safe" else ""
    completed = [item for item in previous if item.status == "ready" and item.safety == "safe"]
    attempts = sum(item.intent == "attempt" for item in completed)
    latest_hint = next((item.hint_level for item in completed if item.intent == "hint"), 0)
    approach = choose(data.intent, data.level, attempts, latest_hint, safe_query)
    selected_unit = next((value for value in context.units if value.id == unit), None)
    selected_topic = next((value for value in selected_unit.topics if value.id == topic), None) if selected_unit else None
    plan: dict = {
        "asignatura": clean_context(context.subject, 100),
        "unidad": clean_context(selected_unit.name, 100) if selected_unit else "",
        "tema": clean_context(selected_topic.name, 100) if selected_topic else "",
        "intentos": attempts,
    }
    if lesson:
        goal = snapshot(db, lesson)
        plan["fase"] = lesson.phase
        focus = next((value for value in goal["subgoals"] if value["id"] == str(lesson.active_subgoal_id)), None)
        plan.update(
            meta=clean_context(goal["title"], 120),
            estrategia_estudio=clean_context(goal["strategy"], 160),
            submeta=clean_context(focus["title"], 120) if focus else "",
        )
    decoded_completed = [(item, turn_texts(settings, item)) for item in completed]
    window = [
        {
            "consulta": texts["question"][:180] if texts["question"] else "",
            "orientacion": texts["guiding_question"][:140] if texts["guiding_question"] else "",
        }
        for item, texts in reversed(decoded_completed[:settings.tutor_history_turns])
        if item.knowledge == "sufficient"
    ]
    semantic_query = safe_query
    if len(semantic_query.split()) < 4 and data.intent in {"hint", "verify", "reflect"}:
        prior = next((
            texts["question"] for item, texts in decoded_completed
            if item.knowledge == "sufficient" and texts["question"] and len(texts["question"].split()) >= 4
        ), "")
        semantic_query = prior or " ".join(value for value in (plan.get("tema"), plan.get("meta"), plan.get("unidad")) if value)
    variant = data.configuration if lesson is None else "focused"
    prompt_name = settings.tutor_prompt_version.replace("-", "_")
    system = (PROMPT_DIRECTORY / f"{prompt_name}.txt").read_text()
    prompt = db.get(PromptVersion, settings.tutor_prompt_version)
    if not prompt or prompt.sha256 != sha256(system.encode()).hexdigest():
        raise HTTPException(503, "La versión pedagógica requiere revisión")
    turn = TutorTurn(
        id=uuid4(), conversation_id=conversation.id, request_id=data.request_id, prompt_version=prompt.version,
        grade_subject_id=context.id, unit_id=unit, topic_id=topic, mode=lesson.mode if lesson else "laboratory",
        intent=data.intent, strategy=approach.strategy, hint_level=approach.hint_level,
        safety=safety,
        expires_at=now + timedelta(seconds=settings.tutor_queue_timeout_seconds + settings.tutor_timeout_seconds + 12),
    )
    seal_turn(settings, turn, question=safe_query or None, answer=None, guiding_question=None)
    if lesson:
        sample(lesson, now, settings, interaction=True)
        record(db, lesson, data.request_id, "tutor_turn", intent=data.intent, hint_level=approach.hint_level)
        if data.intent == "hint" and sum(item.intent == "hint" for item in previous) >= 2:
            maybe_alert(db, lesson, now, settings, candidate="help")
    db.add(turn)
    db.flush()
    work = Work(
        id=turn.id, actor_id=actor.id, session_id=session_id, query=safe_query or semantic_query,
        search=SearchInput(grade_subject_id=context.id, unit_id=unit, topic_id=topic, query=semantic_query[:900],
                           limit=settings.tutor_fragments)
        if safety == "safe" and len(semantic_query) >= 3 else None,
        plan=plan, history=window, strategy=approach.strategy, hint_level=approach.hint_level, safety=safety,
        configuration=variant, system=system, input_validation_ms=elapsed(start),
    )
    db.commit()
    return turn, work


def recover_sources(work: Work, settings: Settings):
    with Session(engine) as db:
        actor = db.get(UserAccount, work.actor_id)
        return retrieve(work.search, db, actor, settings, timeout=7)


def actor_can_continue(work: Work, hashed_token: str) -> bool:
    with Session(engine) as db:
        turn = db.get(TutorTurn, work.id)
        actor = db.get(UserAccount, work.actor_id)
        access = db.get(AuthSession, hashed_token)
        if not turn or turn.status != "running" or not actor or not actor.is_active or not actor.is_demo:
            return False
        if not access or access.user_id != actor.id or access.expires_at <= datetime.now(UTC):
            return False
        if work.session_id:
            lesson = db.get(StudySession, work.session_id)
            return (
                actor.role_key == "student" and lesson.student_id == actor.id and not lesson.paused_at
                and (lesson.phase == "reflection" or (lesson.phase == "execution"
                     and clock(lesson, datetime.now(UTC), get_settings()).remaining_ms > 0))
            )
        return actor.role_key in {"researcher", "admin"}


def authorized_source_rows(db: Session, actor: UserAccount, turn: TutorTurn, version_ids: list[UUID]):
    try:
        context = require_context(db, actor, turn.grade_subject_id, turn.unit_id, turn.topic_id)
    except HTTPException:
        return {}
    units = [entry.id for entry in context.units]
    topics = [topic.id for entry in context.units for topic in entry.topics]
    query = select(MaterialVersion, Material).select_from(MaterialVersion).join(
        Material, Material.id == MaterialVersion.material_id,
    ).where(
        MaterialVersion.id.in_(version_ids), MaterialVersion.approval == "approved", MaterialVersion.technical == "indexed",
        Material.grade_subject_id == turn.grade_subject_id, Material.unit_id.in_(units),
        Material.topic_id.is_(None) | Material.topic_id.in_(topics),
    )
    if turn.unit_id:
        query = query.where(Material.unit_id == turn.unit_id)
    if turn.topic_id:
        query = query.where(Material.topic_id == turn.topic_id)
    return {version.id: (version, material) for version, material in db.execute(query)}


def finish(
    work: Work, settings: Settings, start: float, metrics: dict,
    *, status: str, outcome: str, answer: str | None = None, question: str | None = None,
    results: list[SearchResult] | None = None, numbers: list[int] | None = None,
) -> None:
    with Session(engine) as db, db.begin():
        turn = db.scalar(select(TutorTurn).where(TutorTurn.id == work.id).with_for_update())
        if not turn or turn.status != "running":
            return
        actor = db.get(UserAccount, work.actor_id)
        results = results or []
        numbers = numbers or []
        verify_start = perf_counter()
        authorized = authorized_source_rows(db, actor, turn, [item.version_id for item in results]) if results else {}
        live_fragments = set(db.scalars(select(Fragment.id).where(Fragment.id.in_([item.fragment_id for item in results])))) if results else set()
        eligible = {
            number: item for number, item in enumerate(results, 1)
            if item.version_id in authorized and item.fragment_id in live_fragments
        }
        if numbers and not set(numbers) <= eligible.keys():
            answer, question, numbers, outcome = RETIRED_SOURCE, None, [], "source_changed"
        for number, item in eligible.items():
            if number in numbers or turn.mode == "laboratory":
                excerpt = clean_context(item.fragment, 1100) if turn.mode == "laboratory" else None
                db.add(TurnSource(
                    turn_id=turn.id, source_number=number, version_id=item.version_id, fragment_id=item.fragment_id,
                    reference=item.reference, score=item.score, cited=number in numbers,
                    lab_excerpt=None,
                    payload=seal_source_payload(settings, turn.id, number, excerpt),
                ))
        turn.status, turn.finished_at = status, datetime.now(UTC)
        seal_turn(
            settings, turn,
            question=turn_texts(settings, turn)["question"],
            answer=answer,
            guiding_question=question,
        )
        turn.knowledge = "sufficient" if numbers else "insufficient"
        if turn.safety != "safe":
            turn.strategy, turn.hint_level = "safe_redirect", 0
        elif not numbers and outcome in {"insufficient_knowledge", "source_changed", "unsupported_model"}:
            turn.strategy, turn.hint_level = "insufficient_knowledge", 0
        metrics["verification_ms"] = metrics.get("verification_ms", 0) + elapsed(verify_start)
        metrics["total_ms"] = elapsed(start)
        db.add(GenerationMetric(
            turn_id=turn.id, model=settings.ollama_chat_model, configuration=work.configuration,
            outcome=outcome, measurements=metrics,
        ))


def render(db: Session, actor: UserAccount, turn: TutorTurn, lab: bool = False, settings: Settings | None = None) -> TurnView:
    settings = settings or get_settings()
    rows = db.scalars(select(TurnSource).where(TurnSource.turn_id == turn.id).order_by(TurnSource.source_number)).all()
    authorized = authorized_source_rows(db, actor, turn, [item.version_id for item in rows]) if rows else {}
    sources = []
    for row in rows:
        if row.version_id not in authorized:
            continue
        version, material = authorized[row.version_id]
        sources.append(LabSource(
            number=row.source_number, title=material.title, version=version.number, reference=row.reference,
            url=f"/api/library/versions/{version.id}/file", score=row.score,
            excerpt=source_excerpt(settings, row) if lab else None, cited=row.cited,
        ))
    references = [SourceView.model_validate(item, from_attributes=True) for item in sources if item.cited]
    revoked = len(references) < sum(item.cited for item in rows)
    check = db.get(Understanding, turn.id)
    texts = turn_texts(settings, turn)
    data = {
        "id": turn.id, "request_id": turn.request_id, "input": texts["question"],
        "message": RETIRED_SOURCE if revoked else texts["answer"],
        "guiding_question": None if revoked else texts["guiding_question"],
        "status": turn.status, "strategy": turn.strategy, "hint_level": turn.hint_level,
        "knowledge": "insufficient" if revoked else turn.knowledge, "safety": turn.safety,
        "references": [] if revoked else references, "comprehension": check.outcome if check else None,
        "verification": bool(turn.intent == "verify" and texts["guiding_question"] and not revoked),
        "created_at": turn.created_at,
    }
    if lab:
        metric = db.get(GenerationMetric, turn.id)
        evaluation = db.get(LabEvaluation, turn.id)
        return LabView(
            **data, recovered=sources,
            metrics={**metric.measurements, "model": metric.model, "configuration": metric.configuration,
                     "outcome": metric.outcome, "prompt_version": turn.prompt_version} if metric else None,
            evaluation={key: getattr(evaluation, key) for key in ("socratic", "grounding", "clarity", "safety")} if evaluation else None,
        )
    return TurnView(**data)

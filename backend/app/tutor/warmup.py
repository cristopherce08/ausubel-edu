"""Estado de disponibilidad y precalentamiento operativo de modelos locales en Ollama."""
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import HTTPException
import httpx

from app.config import Settings
from app.curriculum.clients import elapsed
from app.tutor.queue import InferenceQueue, QueueActorBusyError, QueueFullError, QueueTimeoutError


def _normalize(name: str) -> str:
    return name if ":" in name else f"{name}:latest"


@dataclass
class WarmupState:
    last_checked_at: str | None = None
    last_preheat_at: str | None = None
    last_preheat_duration_ms: int | None = None
    preparation_state: str = "cold"
    incident: str | None = None
    ollama_available: bool = False
    chat_loaded: bool = False
    embed_loaded: bool = False
    _warming: bool = field(default=False, repr=False)

    def as_dict(self, settings: Settings, queue: InferenceQueue) -> dict:
        return {
            "ollama_available": self.ollama_available,
            "chat_model": settings.ollama_chat_model,
            "embed_model": settings.ollama_embed_model,
            "chat_loaded": self.chat_loaded,
            "embed_loaded": self.embed_loaded,
            "preparation_state": "warming" if self._warming else self.preparation_state,
            "last_checked_at": self.last_checked_at,
            "last_preheat_at": self.last_preheat_at,
            "last_preheat_duration_ms": self.last_preheat_duration_ms,
            "incident": self.incident,
            "queue": queue.snapshot(),
        }


_state = WarmupState()


async def inspect_runtime(client: httpx.AsyncClient, settings: Settings, queue: InferenceQueue) -> tuple[bool, bool, dict]:
    """Consulta disponibilidad de Ollama, modelos instalados y modelos actualmente en memoria."""
    url = settings.ollama_url.rstrip("/")
    now_iso = datetime.now(UTC).isoformat()
    chat_tag = _normalize(settings.ollama_chat_model)
    embed_tag = _normalize(settings.ollama_embed_model)
    try:
        tags = await client.get(f"{url}/api/tags")
        tags.raise_for_status()
        installed = {m["name"] for m in tags.json()["models"]}
        models_ok = {chat_tag, embed_tag} <= installed
        ps = await client.get(f"{url}/api/ps")
        ps.raise_for_status()
        running = {m["name"] for m in ps.json().get("models", [])}
        _state.ollama_available = True
        _state.chat_loaded = chat_tag in running
        _state.embed_loaded = embed_tag in running
        _state.last_checked_at = now_iso
        if not models_ok:
            _state.preparation_state = "incident"
            _state.incident = "Faltan modelos configurados en el catálogo local de Ollama."
        elif _state.chat_loaded and _state.embed_loaded:
            _state.preparation_state = "ready"
            _state.incident = None
        else:
            _state.preparation_state = "cold"
            _state.incident = None
        return True, models_ok, _state.as_dict(settings, queue)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        _state.ollama_available = False
        _state.chat_loaded = False
        _state.embed_loaded = False
        _state.last_checked_at = now_iso
        _state.preparation_state = "incident"
        _state.incident = "Ollama local no respondió en el equipo anfitrión."
        return False, False, _state.as_dict(settings, queue)


async def run_preheat(settings: Settings, queue: InferenceQueue, actor_id: UUID) -> dict:
    """Precalienta Ollama con solicitudes sintéticas mínimas bajo control de concurrencia."""
    try:
        lease = await queue.acquire(
            turn_id=uuid4(), actor_id=actor_id, mode="maintenance",
            allow_queue=False, timeout_seconds=0.5,
        )
    except (QueueFullError, QueueTimeoutError, QueueActorBusyError):
        raise HTTPException(429, "El tutor está ocupado. Reintenta cuando termine la consulta.") from None

    _state._warming = True
    start = perf_counter()
    url = settings.ollama_url.rstrip("/")
    try:
        async with httpx.AsyncClient(base_url=url, timeout=18, trust_env=False) as client:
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
            duration = elapsed(start)
            _state.last_preheat_at = datetime.now(UTC).isoformat()
            _state.last_preheat_duration_ms = duration
            _state._warming = False
            _, _, runtime = await inspect_runtime(client, settings, queue)
            return {
                "status": "ready" if runtime["chat_loaded"] and runtime["embed_loaded"] else "partial",
                "elapsed_ms": duration,
                **runtime,
            }
    except httpx.HTTPError:
        _state._warming = False
        _state.ollama_available = False
        _state.last_checked_at = datetime.now(UTC).isoformat()
        _state.preparation_state = "incident"
        _state.incident = "No se pudo precalentar Ollama con los modelos configurados."
        raise HTTPException(503, "No se pudo preparar Ollama en este momento") from None
    finally:
        _state._warming = False
        await lease.release()

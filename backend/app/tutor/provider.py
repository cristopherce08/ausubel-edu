import asyncio
from dataclasses import dataclass
import json
from time import perf_counter
from typing import Protocol

import httpx

from app.config import Settings
from app.curriculum.clients import elapsed
from app.tutor.policy import GroundedDraft


class ModelError(Exception):
    """Controlled provider failure without request or generated text."""


@dataclass
class Inference:
    output: str
    model_state: str
    first_token_ms: int | None
    generation_ms: int
    output_tokens: int
    tokens_per_second: float | None
    load_ms: int


class LanguageProvider(Protocol):
    async def generate(self, system: str, context: str, configuration: str) -> Inference: ...


class OllamaProvider:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def generate(self, system: str, context: str, configuration: str) -> Inference:
        settings = self.settings
        model = settings.ollama_chat_model
        model_tag = model if ":" in model else f"{model}:latest"
        url = settings.ollama_url.rstrip("/")
        payload = {
            "model": model, "stream": True, "think": settings.tutor_think,
            "keep_alive": "10m", "format": GroundedDraft.model_json_schema(),
            "options": {
                "num_ctx": settings.tutor_context_tokens,
                "num_predict": settings.tutor_max_tokens,
                "temperature": min(0.5, settings.tutor_temperature + 0.08) if configuration == "exploratory" else settings.tutor_temperature,
                "seed": 42,
            },
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": context}],
        }
        text = []
        first_token = None
        state = "unknown"
        try:
            async with asyncio.timeout(settings.tutor_timeout_seconds):
                async with httpx.AsyncClient(timeout=settings.tutor_timeout_seconds, trust_env=False) as client:
                    try:
                        check = await client.get(f"{url}/api/ps", timeout=2)
                        check.raise_for_status()
                        state = "warm" if any(item["name"] == model_tag for item in check.json()["models"]) else "cold"
                    except (httpx.HTTPError, KeyError, ValueError, TypeError):
                        pass
                    start = perf_counter()
                    size = 0
                    async with client.stream("POST", f"{url}/api/chat", json=payload) as stream:
                        stream.raise_for_status()
                        async for line in stream.aiter_lines():
                            if not line:
                                continue
                            packet = json.loads(line)
                            if packet.get("error"):
                                raise ModelError("provider_unavailable")
                            delta = packet.get("message", {}).get("content", "")
                            if delta:
                                if first_token is None:
                                    first_token = elapsed(start)
                                size += len(delta)
                                if size > 3500:
                                    raise ModelError("provider_invalid_output")
                                text.append(delta)
                            if packet.get("done"):
                                tokens = int(packet.get("eval_count") or 0)
                                duration = int(packet.get("eval_duration") or 0)
                                return Inference(
                                    output="".join(text), model_state=state, first_token_ms=first_token,
                                    generation_ms=elapsed(start), output_tokens=tokens,
                                    tokens_per_second=round(tokens * 1e9 / duration, 1) if duration else None,
                                    load_ms=int((packet.get("load_duration") or 0) / 1e6),
                                )
        except TimeoutError:
            raise ModelError("provider_timeout") from None
        except (httpx.HTTPError, ValueError, TypeError):
            raise ModelError("provider_unavailable") from None
        raise ModelError("provider_incomplete")

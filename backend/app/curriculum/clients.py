from collections import OrderedDict
from hashlib import sha256
from math import isfinite
from threading import Lock
from time import perf_counter
from uuid import UUID

import httpx

from app.config import get_settings


_EMBED_CACHE_MAX = 128
_embed_cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_embed_lock = Lock()


class ServiceError(Exception):
    """Local service failure without request contents."""


def elapsed(start: float) -> int:
    return round((perf_counter() - start) * 1000)


class VectorClients:
    def __init__(self, http: httpx.Client):
        self.http = http
        self.settings = get_settings()
        self.model = self.settings.ollama_embed_model
        self.ollama = self.settings.ollama_url.rstrip("/")
        self.qdrant = self.settings.qdrant_url.rstrip("/")

    def request(self, method: str, url: str, body: dict | None = None) -> dict:
        try:
            response = self.http.request(method, url, json=body)
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError
            return data
        except (httpx.HTTPError, ValueError):
            raise ServiceError("local_service_unavailable") from None

    @property
    def model_name(self) -> str:
        return self.model if ":" in self.model else f"{self.model}:latest"

    def state(self) -> str:
        try:
            tags = self.request("GET", f"{self.ollama}/api/ps").get("models", [])
            return "warm" if any(item.get("name") == self.model_name for item in tags) else "cold"
        except ServiceError:
            return "unknown"

    def collection(self) -> str:
        models = self.request("GET", f"{self.ollama}/api/tags").get("models", [])
        digest = next((item.get("digest") for item in models if item.get("name") == self.model_name), None)
        if not digest:
            raise ServiceError("embedding_model_missing")
        key = sha256(f"{self.model_name}:{digest}".encode()).hexdigest()[:16]
        return f"ausubel_{self.settings.app_profile}_{key}"

    def embed(self, inputs: list[str], *, use_cache: bool = False) -> list[list[float]]:
        if use_cache and len(inputs) == 1:
            key = (self.model_name, inputs[0])
            with _embed_lock:
                cached = _embed_cache.get(key)
                if cached is not None:
                    _embed_cache.move_to_end(key)
                    return [list(cached)]
        data = self.request("POST", f"{self.ollama}/api/embed", {
            "model": self.model, "input": inputs, "truncate": False, "keep_alive": "10m",
            "options": {"num_ctx": 4096},
        })
        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(inputs):
            raise ServiceError("invalid_embedding")
        dimension = len(vectors[0]) if vectors and isinstance(vectors[0], list) else 0
        if not dimension or any(
            not isinstance(vector, list) or len(vector) != dimension or
            not all(isinstance(value, (int, float)) and isfinite(value) for value in vector)
            for vector in vectors
        ):
            raise ServiceError("invalid_embedding")
        if use_cache and len(inputs) == 1:
            key = (self.model_name, inputs[0])
            with _embed_lock:
                _embed_cache[key] = list(vectors[0])
                _embed_cache.move_to_end(key)
                if len(_embed_cache) > _EMBED_CACHE_MAX:
                    _embed_cache.popitem(last=False)
        return vectors

    def ensure_collection(self, collection: str, dimension: int) -> None:
        url = f"{self.qdrant}/collections/{collection}"
        try:
            current = self.http.get(url)
        except httpx.HTTPError:
            raise ServiceError("local_service_unavailable") from None
        if current.status_code == 404:
            self.request("PUT", url, {"vectors": {"size": dimension, "distance": "Cosine"}})
        result = self.request("GET", url).get("result", {}).get("config", {}).get("params", {}).get("vectors", {})
        if result.get("size") != dimension or result.get("distance") != "Cosine":
            raise ServiceError("incompatible_vector_collection")

    def remove(self, collection: str, version_id: UUID) -> None:
        self.request("POST", f"{self.qdrant}/collections/{collection}/points/delete?wait=true", {
            "filter": {"must": [{"key": "version_id", "match": {"value": str(version_id)}}]},
        })

    def upsert(self, collection: str, points: list[dict]) -> None:
        self.request("PUT", f"{self.qdrant}/collections/{collection}/points?wait=true", {"points": points})

    def verify(self, collection: str, ids: list[str]) -> None:
        points = self.request("POST", f"{self.qdrant}/collections/{collection}/points", {"ids": ids}).get("result", [])
        if {item.get("id") for item in points} != set(ids):
            raise ServiceError("index_verification_failed")

    def query(self, collection: str, vector: list[float], filters: list[dict], limit: int) -> list[dict]:
        value = self.request("POST", f"{self.qdrant}/collections/{collection}/points/query", {
            "query": vector, "filter": {"must": filters},
            "limit": limit, "score_threshold": self.settings.rag_min_score, "with_payload": False,
        })
        return value.get("result", {}).get("points", [])

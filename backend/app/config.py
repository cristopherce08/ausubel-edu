from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings
from sqlalchemy import URL


class Settings(BaseSettings):
    postgres_host: str = "postgres"
    postgres_db: str = "ausubel"
    postgres_user: str = "ausubel"
    postgres_password: SecretStr = Field(min_length=24)
    app_origin: str = "http://localhost:4280"
    app_profile: Literal["demo", "institutional"] = "demo"
    session_cookie_secure: bool = False
    session_ttl_minutes: int = Field(default=120, ge=5, le=480)
    qdrant_url: str = "http://qdrant:6333"
    ollama_url: str = "http://host.docker.internal:11434"
    ollama_chat_model: str = "qwen3:4b"
    ollama_embed_model: str = "bge-m3:latest"
    service_timeout_seconds: float = Field(default=3, ge=1, le=10)
    study_field_key: Path = Path("/run/secrets/ausubel-fields")
    document_root: Path = Path("/app/storage")
    document_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=24 * 1024 * 1024)
    rag_chunk_tokens: int = Field(default=520, ge=400, le=700)
    rag_overlap_tokens: int = Field(default=60, ge=0, le=120)
    rag_min_score: float = Field(default=0.47, ge=0, le=1)
    study_demo_planning_seconds: int = Field(default=90, ge=15, le=600)
    study_demo_execution_seconds: int = Field(default=300, ge=30, le=1500)
    study_demo_reflection_seconds: int = Field(default=60, ge=15, le=600)
    study_presence_seconds: int = Field(default=25, ge=5, le=90)
    study_idle_alert_seconds: int = Field(default=70, ge=5, le=600)
    study_alert_gap_seconds: int = Field(default=25, ge=2, le=180)
    study_alert_limit: int = Field(default=4, ge=1, le=10)
    tutor_prompt_version: Literal["ausubel-1", "ausubel-2", "ausubel-3"] = "ausubel-3"
    tutor_temperature: float = Field(default=0.15, ge=0, le=0.5)
    tutor_max_tokens: int = Field(default=180, ge=100, le=420)
    tutor_context_tokens: int = Field(default=4096, ge=3072, le=8192)
    tutor_timeout_seconds: float = Field(default=38, ge=10, le=75)
    tutor_fragments: int = Field(default=3, ge=1, le=4)
    tutor_history_turns: int = Field(default=2, ge=0, le=3)
    tutor_think: bool = False
    tutor_concurrency: int = Field(default=2, ge=1, le=3)
    tutor_queue_max: int = Field(default=6, ge=1, le=20)
    tutor_queue_timeout_seconds: float = Field(default=20, ge=1, le=45)
    tutor_retention_days: int = Field(default=14, ge=1, le=90)
    automation_token: SecretStr | None = None

    @field_validator("automation_token", mode="before")
    @classmethod
    def blank_token_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("ollama_chat_model", "ollama_embed_model")
    @classmethod
    def local_model_only(cls, value: str) -> str:
        if not value or value != value.strip() or "cloud" in value.casefold():
            raise ValueError("Configura un modelo local de Ollama")
        return value

    @model_validator(mode="after")
    def validate_network(self) -> "Settings":
        origin = urlsplit(self.app_origin)
        if (
            origin.hostname not in {"localhost", "127.0.0.1", "::1"}
            or origin.netloc != (f"[{origin.hostname}]" if origin.hostname == "::1" else origin.hostname)
            + (f":{origin.port}" if origin.port else "")
            or origin.path or origin.query or origin.fragment
            or origin.scheme != ("https" if self.session_cookie_secure else "http")
            or (self.app_profile == "institutional" and not self.session_cookie_secure)
        ):
            raise ValueError("APP_ORIGIN debe coincidir con el perfil y su puerto local")
        ollama = urlsplit(self.ollama_url)
        if (
            ollama.scheme != "http"
            or ollama.hostname not in {"localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama"}
            or ollama.username or ollama.password or ollama.query or ollama.fragment
            or ollama.path not in {"", "/"}
        ):
            raise ValueError("OLLAMA_URL debe apuntar a Ollama local")
        return self

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            database=self.postgres_db,
        )

    @property
    def cookie_name(self) -> str:
        return "__Host-ausubel_session" if self.session_cookie_secure else "ausubel_session"


@lru_cache
def get_settings() -> Settings:
    return Settings()

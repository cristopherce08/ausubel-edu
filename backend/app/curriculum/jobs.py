from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from app.config import get_settings
from app.curriculum.models import MaterialVersion


def storage_path(version_id: UUID, suffix: str) -> Path:
    return get_settings().document_root / f"{version_id}{suffix}"


def enqueue(version: MaterialVersion, operation: str) -> None:
    version.operation = operation
    version.technical = "queued"
    version.attempts = 0
    version.error = None
    version.job_token = uuid4()
    version.available_at = datetime.now(UTC)

"""Pruebas de integración en CI (FastAPI + PostgreSQL + Qdrant sin requerir Ollama ni GPU)."""
import os
from pathlib import Path
import sys

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.main import app


def test_ci_live_ready_and_automation_endpoints_without_ollama():
    token = os.environ["AUTOMATION_TOKEN"]
    headers = {"Authorization": f"Bearer {token}", "X-N8N-Execution-Id": "ci-integ-1"}

    with TestClient(app) as client:
        live = client.get("/api/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "alive"}

        # Ollama no existe en el runner cloud de CI -> /ready devuelve 503 honestamente sin simular éxito
        ready = client.get("/api/health/ready")
        assert ready.status_code == 503
        assert ready.json() == {"ready": False}

        # Bloqueo fail-closed sin token y con token inválido
        assert client.post("/api/automation/aut-02/health-check").status_code == 401
        assert client.post(
            "/api/automation/aut-02/health-check",
            headers={"Authorization": "Bearer invalid-ci-token"},
        ).status_code == 401

        # Catálogo + flujos que no requieren LLM externo (AUT-02, AUT-03, AUT-04, AUT-05)
        cat = client.get("/api/automation/catalog", headers=headers)
        assert cat.status_code == 200
        assert len(cat.json()["workflows"]) == 5

        aut02 = client.post("/api/automation/aut-02/health-check", headers=headers, json={"trigger_source": "test"})
        assert aut02.status_code == 200
        aut02_data = aut02.json()
        # PostgreSQL y Qdrant en servicio CI están arriba; Ollama abajo -> error registrado honestamente
        assert aut02_data["summary"]["services"]["postgres"]["available"] is True
        assert aut02_data["summary"]["services"]["qdrant"]["available"] is True
        assert aut02_data["summary"]["services"]["ollama"]["available"] is False
        assert aut02_data["status"] == "error"

        aut04 = client.post("/api/automation/aut-04/pending-materials", headers=headers, json={"trigger_source": "test"})
        assert aut04.status_code == 200
        assert aut04.json()["workflow_code"] == "AUT-04"

        aut03 = client.post("/api/automation/aut-03/synthetic-report", headers=headers, json={"trigger_source": "test"})
        assert aut03.status_code == 200
        assert aut03.json()["workflow_code"] == "AUT-03"

        aut05 = client.post("/api/automation/aut-05/backup-coordinate", headers=headers, json={"trigger_source": "test"})
        assert aut05.status_code == 200
        assert aut05.json()["summary"]["docker_socket_mounted"] is False

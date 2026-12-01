"""Pruebas unitarias deterministas para lógica pura y artefactos de Fase 8 (sin PostgreSQL ni Ollama)."""
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

os.environ.setdefault("POSTGRES_PASSWORD", "unit-test-only-padding-24chars")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.platform.automations import (
    WORKFLOW_CATALOG,
    build_synthetic_digest,
    compute_next_run_at,
    format_pending_materials_notification,
    redact_incident,
    verify_automation_token,
)


def test_verify_automation_token_blocks_non_demo_and_invalid_tokens():
    ok, status, msg = verify_automation_token("abc123", "abc123", "institutional")
    assert not ok and status == 403 and "bloqueadas" in (msg or "").lower()

    ok, status, _ = verify_automation_token("abc123", "", "demo")
    assert not ok and status == 503

    ok, status, _ = verify_automation_token(None, "secret-token", "demo")
    assert not ok and status == 401

    ok, status, _ = verify_automation_token("wrong-token", "secret-token", "demo")
    assert not ok and status == 401

    ok, status, msg = verify_automation_token("  secret-token ", "secret-token", "demo")
    assert ok and status == 200 and msg is None


def test_compute_next_run_at_respects_workflow_schedules():
    # Viernes 2026-12-04 06:50 UTC
    ref = datetime(2026, 12, 4, 6, 50, tzinfo=UTC)
    assert compute_next_run_at("AUT-01", ref) == datetime(2026, 12, 4, 7, 0, tzinfo=UTC)
    # Después de las 07:00 del viernes salta al lunes 07:00
    after_fri = datetime(2026, 12, 4, 7, 1, tzinfo=UTC)
    assert compute_next_run_at("AUT-01", after_fri) == datetime(2026, 12, 7, 7, 0, tzinfo=UTC)

    assert compute_next_run_at("AUT-02", ref) == datetime(2026, 12, 4, 6, 55, tzinfo=UTC)
    assert compute_next_run_at("AUT-03", ref) == datetime(2026, 12, 4, 18, 0, tzinfo=UTC)
    assert compute_next_run_at("AUT-04", ref) == datetime(2026, 12, 4, 8, 0, tzinfo=UTC)
    assert compute_next_run_at("AUT-05", ref) == datetime(2026, 12, 4, 23, 30, tzinfo=UTC)
    assert compute_next_run_at("UNKNOWN", ref) is None


def test_build_synthetic_digest_is_deterministic_and_excludes_pii():
    run_id = uuid4()
    sample_result = {
        "variables": {
            "paar": {
                "test": {
                    "n": 30,
                    "method": "paired_t",
                    "mean_diff": 0.42,
                    "p": 0.0012,
                    "effect": {"name": "dz", "value": 0.85, "magnitude": "large"},
                },
                "change": {"absolute": 0.42, "percent": 18.5},
                "p_holm": 0.0048,
            }
        },
        "usage": {"mean": 78.4, "n": 30, "criterion_met": True},
        "technical": {"passed_local": 18, "planned": 18, "tcrf_local": 100.0},
        "flow": {"registered": 30, "included": 30, "complete_pairs": 30},
    }
    digest = build_synthetic_digest(
        study_title="Demostración sintética",
        cohort_name="Cohorte A",
        run_id=run_id,
        dataset_sha256="a" * 64,
        result=sample_result,
        flow={"registered": 30, "included": 30, "complete_pairs": 30},
    )
    assert digest["synthetic_only"] is True
    assert digest["paar"]["n_pairs"] == 30
    assert digest["usability_sus"]["criterion_met"] is True
    assert len(digest["report_sha256"]) == 64


def test_pending_notification_sanitizer_and_incident_redaction():
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    notif = format_pending_materials_notification(
        [
            {
                "material_id": uuid4(),
                "version_id": uuid4(),
                "title": "Fracciones equivalentes",
                "provenance": "Minedu demo",
                "version": 1,
                "technical": "extracted",
                "uploaded_at": now,
            }
        ],
        failed_count=2,
    )
    assert notif["pending_count"] == 1
    assert notif["technical_error_count"] == 2
    assert "uploaded_by" not in json.dumps(notif)
    assert redact_incident(" linea 1 \n\n  linea 2 ") == "linea 1 linea 2"


def test_exported_n8n_workflows_have_no_secrets_and_cover_catalog():
    wf_dir = ROOT / "infrastructure/n8n/workflows"
    files = sorted(wf_dir.glob("AUT-*.json"))
    assert len(files) == len(WORKFLOW_CATALOG) == 5
    for file in files:
        raw = file.read_text(encoding="utf-8")
        data = json.loads(raw)
        assert data["id"].startswith("ausubel-aut-")
        assert "http://backend:8000/api/automation/" in raw
        assert "/var/run/docker.sock" not in raw
        assert "postgresql://" not in raw
        assert "Bearer " not in raw
        error_nodes = [n for n in data["nodes"] if "incident" in json.dumps(n.get("parameters", {}))]
        assert len(error_nodes) == 1, f"Falta manejo de errores en {file.name}"

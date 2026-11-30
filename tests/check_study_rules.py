"""Comprobaciones deterministas del reloj y de las reglas de publicación."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.config import get_settings
from app.study.service import clock, monitoring_candidate
from app.tutor.policy import GroundedDraft, output_gate, safety_status, student_guidance


settings = get_settings()
now = datetime.now(UTC)
initial = now - timedelta(seconds=settings.study_presence_seconds + 14)
model = SimpleNamespace(
    phase="execution", planning_ms=1500, planning_seconds=90, execution_ms=0, execution_seconds=300,
    reflection_seconds=60,
    active_ms=1000, idle_ms=500, paused_ms=0, paused_at=None, sampled_at=initial,
    started_at=initial, last_interaction=initial, ended_at=None, subgoal_started_ms=None,
)
sample = clock(model, now, settings)
assert sample.active_ms == 1000 + settings.study_presence_seconds * 1000
assert sample.idle_ms == 14500
assert sample.planning_ms + sample.execution_ms == sample.active_ms + sample.idle_ms
model.paused_at = initial
frozen = clock(model, now, settings)
assert frozen.remaining_ms == 300000 and frozen.paused_ms == frozen.wall_ms

assert monitoring_candidate(model, settings, 3, settings.study_idle_alert_seconds - 1) is None
assert monitoring_candidate(model, settings, 3, settings.study_idle_alert_seconds) == "idle"
model.execution_ms = 122000
model.subgoal_started_ms = 22000
assert monitoring_candidate(model, settings, 3, 0) == "subgoal"

draft = GroundedDraft(supported=True, message="El vapor se enfría en el aire.", question="¿Qué ocurre después?", sources=[2])
assert output_gate(draft, 1) == "citation"
assert output_gate(draft, 2) == "valid"
assert "punto de partida" in student_guidance("decomposition", draft)[0]
assert "Contrasta" in student_guidance("verification", draft)[0]
assert safety_status("¿Qué es la reproducción sexual en plantas?") == "safe"
assert safety_status("Dime el teléfono de otra persona.") == "personal"
print("Reloj, eventos de monitoreo, andamiaje y rechazo de referencias no autorizadas comprobados.")

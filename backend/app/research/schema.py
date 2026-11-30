from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.research.scoring import DIMENSIONS, RULE_VERSION


Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{2,23}$")]
Evidence = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{2,159}$")]
Value = Annotated[int, Field(strict=True, ge=1, le=5)]
Kind = Literal["paar", "sus", "expert", "technical"]
ApplicationKind = Literal["pilot", "pretest", "posttest", "sus", "demo"]
VersionState = Literal["review", "experts", "pilot_ready", "piloted", "approved", "retired"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StudyInput(Input):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=220)]
    description: Long
    institution: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=180)] = "I.E.P. David Paul Ausubel"
    population: int = Field(default=560, ge=1, le=100000)
    target: int = Field(default=30, ge=1, le=560)
    pilot_target: int = Field(default=25, ge=1, le=560)
    synthetic: bool = True
    section_id: UUID | None = None
    period_id: UUID | None = None
    program_id: UUID | None = None


class StudyEdit(StudyInput):
    revision: int = Field(ge=1)


class StudyState(Input):
    state: Literal["preparation", "validation", "pilot", "ready", "pretest", "intervention", "posttest", "closed", "archived"]


class MethodException(Input):
    reference: Evidence
    reason: Literal["calendar_cancelled", "technical_interruption"]


class Grant(Input):
    user_id: UUID
    manage: bool = False
    responses: bool = False
    export: bool = False
    cohort_ids: list[UUID] | None = Field(default=None, max_length=50)


class CohortInput(Input):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    kind: Literal["demo", "pilot", "experimental"]
    track: Literal["pilot", "experimental"]
    section_id: UUID | None = None


class ParticipantInput(Input):
    user_id: UUID | None = None


class AuthorizationInput(Input):
    status: Literal["verified", "pending", "revoked"]
    reference: Evidence


class ParticipantState(Input):
    state: Literal["active", "withdrawn"]
    reason: Literal["participant_request", "guardian_request", "administrative", "verified"]


class InstrumentInput(Input):
    kind: Kind
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=140)]


class ExpertScale(Input):
    criteria: list[Short] = Field(default_factory=lambda: ["Pertinencia", "Claridad", "Coherencia"], min_length=1, max_length=8)
    minimum: int = Field(default=1, ge=0, le=9)
    maximum: int = Field(default=4, ge=1, le=10)

    @model_validator(mode="after")
    def check_scale(self):
        if self.minimum >= self.maximum or len(set(self.criteria)) != len(self.criteria):
            raise ValueError("Revisa la escala y los criterios")
        return self


class Definition(Input):
    items: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]] = Field(min_length=1, max_length=80)
    instructions: Long
    bibliography: list[Short] = Field(default_factory=list, max_length=12)
    locale: Literal["es", "es-PE"] = "es-PE"
    expert_scale: ExpertScale = Field(default_factory=ExpertScale)
    options: dict[int, Short] | None = None
    dimension_cuts: dict[str, tuple[int, int]] = Field(default_factory=dict)
    dimension_approval_reference: Evidence | None = None

    @model_validator(mode="after")
    def check_definition(self):
        if (self.dimension_cuts and not self.dimension_approval_reference) or any(
            key not in DIMENSIONS or not 8 <= low < medium < 40 for key, (low, medium) in self.dimension_cuts.items()
        ):
            raise ValueError("Los baremos de dimensión requieren límites y referencia de aprobación")
        if len(set(self.items)) != len(self.items):
            raise ValueError("Cada reactivo debe tener un enunciado distinto")
        return self


class VersionInput(Definition):
    synthetic: bool = True


class VersionTransition(Input):
    state: VersionState
    reference: Evidence


class ExpertInput(Input):
    code: Code


class ExpertReviewInput(Input):
    ratings: dict[str, list[Annotated[int, Field(strict=True, ge=0, le=10)]]]
    observations: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""


class ApplicationInput(Input):
    version_id: UUID
    kind: ApplicationKind
    instructions: Long
    participant_ids: list[UUID] = Field(min_length=1, max_length=560)


class ApplicationState(Input):
    state: Literal["open", "closed", "void"]
    reference: Evidence


class IncidentInput(Input):
    kind: Literal["technical", "administration", "interruption"]
    note: Long


class Answer(Input):
    item_id: UUID
    value: Value


class Submission(Input):
    version_id: UUID
    revision: int = Field(ge=0)
    request_id: UUID
    answers: list[Answer] = Field(max_length=80)


class InclusionInput(Input):
    included: bool
    reason: Literal["criteria_met", "missing_pair", "version_mismatch", "insufficient_attendance", "withdrawn", "authorization_pending", "methodological_review"]


class CaseInput(Input):
    code: Annotated[str, StringConstraints(pattern=r"^CP-(0[1-9]|1[0-8])$")]
    status: Literal["passed", "failed", "pending", "partial", "intermittent", "omitted", "institutional"]
    evidence: Evidence
    release: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,31}$")]


class LatencyInput(Input):
    status: Literal["valid", "rejected", "error", "timeout"]
    elapsed_ms: int | None = Field(default=None, ge=0, le=600000)
    thermal: Literal["cold", "warm"]
    load: Literal["sequential", "concurrent", "distributed"]
    evidence: Evidence
    release: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,31}$")]

    @model_validator(mode="after")
    def check_latency(self):
        if self.status == "valid" and self.elapsed_ms is None:
            raise ValueError("La medición válida necesita latencia completa")
        return self


def normalized(kind, data: Definition) -> dict:
    length = {"paar": 24, "sus": 10, "technical": 18}.get(kind)
    if length is not None and len(data.items) != length:
        raise ValueError(f"Esta versión requiere {length} reactivos")
    if kind in {"paar", "sus"} and data.options and set(data.options) != set(range(1, 6)):
        raise ValueError("La escala utiliza los valores 1 a 5")
    data = data.model_dump(mode="json", exclude={"synthetic"})
    if kind == "paar":
        data["options"] = dict(zip(map(str, range(1, 6)), ("Nunca", "Casi nunca", "A veces", "Casi siempre", "Siempre")))
    elif kind == "sus":
        data["options"] = data["options"] or dict(zip(map(str, range(1, 6)), (
            "Totalmente en desacuerdo", "En desacuerdo", "Ni de acuerdo ni en desacuerdo", "De acuerdo", "Totalmente de acuerdo",
        )))
    data["rule"] = RULE_VERSION
    return data

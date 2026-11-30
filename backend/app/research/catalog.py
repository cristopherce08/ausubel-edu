from hashlib import sha256
import json
from uuid import UUID, uuid4

from fastapi import APIRouter
from sqlalchemy import func, or_, select

from app.academics.models import AcademicPeriod, Enrollment, Grade, Section
from app.auth.dependencies import Config, Database
from app.auth.models import UserAccount
from app.research.access import Analyst, Manager, access, authorization_states, authorized, cohort_member, event, fail, origin, scoped
from app.research.models import Application, Authorization, Cohort, Expert, ExpertReview, Instrument, Participant, ScientificEvent, Study, StudyAccess, Version
from app.research.schema import AuthorizationInput, CohortInput, Definition, ExpertInput, ExpertReviewInput, Grant, InstrumentInput, ParticipantInput, ParticipantState, StudyEdit, StudyInput, VersionInput, VersionTransition, normalized
from app.research.scoring import aiken
from app.study.completion_models import Intervention
from app.study.private import reveal, seal


router = APIRouter(prefix="/research", tags=["Centro de Investigación"])
VERSION_TRANSITIONS = {"draft": "review", "review": "experts", "experts": "pilot_ready",
                       "pilot_ready": "piloted", "piloted": "approved"}
TITLE = ("Implementación de un Tutor Virtual para el aprendizaje autorregulado de estudiantes "
         "de educación secundaria de una institución educativa privada, Piura 2026")


def fields(row, *names):
    return {key: getattr(row, key) for key in names}


def study_view(row):
    return {**fields(row, "id", "title", "description", "institution", "section_id", "period_id", "program_id",
                     "population", "target", "pilot_target", "state", "synthetic", "revision", "created_at"),
            "design": "preexperimental_one_group", "sequence": "O1 → X → O2"}


def version_view(row):
    return fields(row, "id", "instrument_id", "number", "state", "synthetic", "definition", "fingerprint", "created_at")


@router.get("/studies")
def studies(db: Database, actor: Manager):
    return [study_view(row) for row in db.scalars(select(Study).join(StudyAccess).where(
        StudyAccess.user_id == actor.id, or_(StudyAccess.manage, StudyAccess.responses, StudyAccess.export),
    ).order_by(Study.created_at.desc()))]


@router.get("/options")
def study_options(db: Database, actor: Manager):
    sections = db.execute(select(Section, Grade, AcademicPeriod).join(Grade, Grade.id == Section.grade_id)
                          .join(AcademicPeriod, AcademicPeriod.id == Section.period_id)
                          .where(Section.active, Grade.active, Grade.ordinal == 4, AcademicPeriod.active)
                          .order_by(AcademicPeriod.starts_on.desc(), Section.name)).all()
    programs = db.scalars(select(Intervention).where(Intervention.status.in_(["draft", "ready"])).order_by(Intervention.created_at.desc())).all()
    researchers = db.scalars(select(UserAccount).where(UserAccount.role_key == "researcher", UserAccount.is_active, UserAccount.is_demo)).all()
    students = db.execute(select(UserAccount.id, UserAccount.code, Enrollment.section_id).join(
        Enrollment, Enrollment.student_id == UserAccount.id,
    ).where(UserAccount.role_key == "student", UserAccount.is_active, UserAccount.is_demo, Enrollment.active)
      .order_by(UserAccount.code)).all()
    grouped = {}
    for uid, code, sid in students:
        grouped.setdefault(sid, []).append({"id": uid, "code": code})
    return {"title": TITLE, "sections": [{"id": row.id, "name": row.name, "period_id": period.id, "period": period.name,
                                        "students": grouped.get(row.id, [])} for row, _, period in sections],
            "programs": [fields(row, "id", "section_id", "title", "status") for row in programs],
            "researchers": [fields(row, "id", "code") for row in researchers]}


def validate_setup(db, data, study_id=None):
    if data.target > data.population:
        fail("La muestra prevista debe ser menor o igual a la población", 422)
    if data.period_id and not db.get(AcademicPeriod, data.period_id):
        fail("Periodo académico no disponible", 422)
    if data.section_id:
        validate_section(db, data.section_id)
        section = db.get(Section, data.section_id)
        if data.period_id and data.period_id != section.period_id:
            fail("La sección no pertenece al periodo indicado", 422)
    if data.program_id:
        db.execute(select(Intervention.id).where(Intervention.id == data.program_id).with_for_update())
        program = db.get(Intervention, data.program_id)
        attached = db.scalar(select(Study.id).where(Study.program_id == data.program_id))
        if not program or program.section_id != data.section_id or not data.synthetic or (attached and attached != study_id):
            fail("El calendario debe pertenecer al mismo grupo de demostración y estar libre", 422)


def validate_section(db, section_id):
    section = db.get(Section, section_id)
    if not section or not section.active or db.get(Grade, section.grade_id).ordinal != 4:
        fail("Selecciona una sección activa de cuarto de secundaria", 422)


@router.post("/studies", status_code=201, dependencies=origin)
def new_study(data: StudyInput, db: Database, actor: Manager):
    validate_setup(db, data)
    row = Study(id=uuid4(), owner_id=actor.id, **data.model_dump())
    db.add(row)
    db.flush()
    is_researcher = actor.role_key == "researcher"
    db.add(StudyAccess(study_id=row.id, user_id=actor.id, manage=True, responses=is_researcher, export=is_researcher))
    event(db, row.id, actor, "study_created", revision=1)
    db.commit()
    return study_view(row)


@router.put("/studies/{sid}", dependencies=origin)
def edit_study(sid: UUID, data: StudyEdit, db: Database, actor: Manager):
    row = access(db, sid, actor, lock=True)
    if row.state not in {"draft", "preparation"} or row.revision != data.revision or row.synthetic != data.synthetic:
        fail("La configuración cambió o el protocolo ya está en ejecución")
    if db.scalar(select(Cohort.id).where(Cohort.study_id == sid).limit(1)) and (row.section_id, row.period_id) != (data.section_id, data.period_id):
        fail("La sección y el periodo quedan fijos al crear una cohorte")
    validate_setup(db, data, sid)
    changes = data.model_dump(exclude={"revision"})
    previous = {key: str(getattr(row, key)) for key in changes if getattr(row, key) != changes[key]}
    for key, value in changes.items():
        setattr(row, key, value)
    row.revision += 1
    event(db, sid, actor, "study_edited", revision=row.revision, previous=previous)
    db.commit()
    return study_view(row)


@router.put("/studies/{sid}/access", dependencies=origin)
def grant_access(sid: UUID, data: Grant, db: Database, actor: Manager):
    row = access(db, sid, actor, lock=True)
    account = db.get(UserAccount, data.user_id)
    if row.owner_id != actor.id or not account or not account.is_active or account.role_key != "researcher" or account.id == actor.id:
        fail("Solo el responsable asigna permisos a otro investigador activo", 403)
    if data.cohort_ids is not None:
        for cid in set(data.cohort_ids):
            scoped(db, Cohort, cid, sid)
    db.merge(StudyAccess(study_id=sid, **data.model_dump(mode="json", exclude={"user_id"}), user_id=account.id))
    event(db, sid, actor, "study_access_changed", user_id=str(account.id), manage=data.manage,
          responses=data.responses, export=data.export)
    db.commit()
    return {"saved": True}


@router.get("/studies/{sid}/access")
def study_access(sid: UUID, db: Database, actor: Manager):
    row = access(db, sid, actor)
    if row.owner_id != actor.id:
        fail("Esta operación corresponde al responsable del estudio", 403)
    results = db.execute(select(StudyAccess, UserAccount.code).join(UserAccount).where(StudyAccess.study_id == sid))
    return [{**fields(grant, "user_id", "manage", "responses", "export", "cohort_ids"), "code": code} for grant, code in results]


@router.get("/studies/{sid}")
def study_detail(sid: UUID, db: Database, actor: Manager):
    study = access(db, sid, actor, "view", study_view=True)
    cohorts = db.scalars(select(Cohort).where(Cohort.study_id == sid).order_by(Cohort.name)).all()
    catalog = db.scalars(select(Instrument).where(Instrument.study_id == sid).order_by(Instrument.name))
    availability = db.execute(select(Participant.cohort_id, func.count()).where(Participant.study_id == sid)
                              .group_by(Participant.cohort_id)).all()
    counts = dict(availability)
    permissions = db.get(StudyAccess, (sid, actor.id))
    institution = authorization_states(db, sid).get("institution")
    if permissions.cohort_ids is not None:
        cohorts = [item for item in cohorts if str(item.id) in permissions.cohort_ids]
    return {**study_view(study),
            "owner": actor.id == study.owner_id, "can_manage": permissions.manage, "can_read": permissions.responses, "can_export": permissions.export,
            "institution_status": institution.status if institution else "pending",
            "cohorts": [{**fields(c, "id", "name", "kind", "track", "section_id"), "participants": counts.get(c.id, 0)} for c in cohorts],
            "instruments": [{**fields(i, "id", "name", "kind"),
                             "versions": [version_view(v) for v in db.scalars(select(Version).where(
                                 Version.instrument_id == i.id).order_by(Version.number.desc()))]} for i in catalog]}


@router.get("/studies/{sid}/audit")
def audit(sid: UUID, db: Database, actor: Manager):
    access(db, sid, actor, study_view=True)
    scope = db.get(StudyAccess, (sid, actor.id)).cohort_ids
    query = select(ScientificEvent).where(ScientificEvent.study_id == sid)
    if scope is not None:
        query = query.where(ScientificEvent.cohort_id.in_([UUID(key) for key in scope]))
    return [fields(row, "action", "actor_id", "cohort_id", "occurred_at", "details") for row in db.scalars(
        query.order_by(ScientificEvent.occurred_at.desc()).limit(250))]


@router.post("/studies/{sid}/cohorts", status_code=201, dependencies=origin)
def create_cohort(sid: UUID, data: CohortInput, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True)
    if study.state in {"closed", "archived"}:
        fail("El estudio está cerrado")
    if study.synthetic != (data.kind == "demo") or (data.kind != "demo" and data.kind != data.track):
        fail("La cohorte no corresponde al tipo de estudio", 422)
    if data.section_id:
        validate_section(db, data.section_id)
    if data.track == "experimental" and study.section_id and data.section_id != study.section_id:
        fail("La cohorte debe usar la sección del protocolo", 422)
    if db.scalar(select(Cohort.id).where(Cohort.study_id == sid, Cohort.name == data.name)):
        fail("Ya existe una cohorte con ese nombre")
    item = Cohort(study_id=sid, **data.model_dump())
    db.add(item)
    db.flush()
    event(db, sid, actor, "cohort_created", item.id, kind=item.kind, track=item.track)
    db.commit()
    return fields(item, "id", "name", "kind", "track", "section_id")


@router.post("/studies/{sid}/cohorts/{cid}/participants", status_code=201, dependencies=origin)
def add_participant(sid: UUID, cid: UUID, data: ParticipantInput, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True, cohort_id=cid)
    cohort = scoped(db, Cohort, cid, sid)
    if not study.synthetic or cohort.kind != "demo":
        fail("La incorporación de participantes reales permanece bloqueada", 403)
    if study.state in {"closed", "archived"}:
        fail("El estudio está cerrado")
    if data.user_id:
        account = db.scalar(select(UserAccount).where(UserAccount.id == data.user_id).with_for_update())
        if not account or not account.is_demo or not account.is_active or account.role_key != "student":
            fail("Elige una cuenta estudiantil ficticia activa", 422)
        if cohort.section_id and not db.scalar(select(Enrollment.id).where(
            Enrollment.section_id == cohort.section_id, Enrollment.student_id == account.id, Enrollment.active,
        )):
            fail("La cuenta requiere matrícula activa en el grupo de la cohorte", 422)
        if db.scalar(select(Participant.id).where(Participant.user_id == account.id)):
            fail("La cuenta ya está vinculada a un participante de investigación")
    row = Participant(study_id=sid, cohort_id=cid, user_id=data.user_id, code="D-"+uuid4().hex[:16].upper())
    db.add(row)
    db.flush()
    event(db, sid, actor, "participant_created", cid, participant=row.code)
    db.commit()
    return fields(row, "id", "code", "state", "joined_at")


@router.get("/studies/{sid}/cohorts/{cid}/participants")
def participants(sid: UUID, cid: UUID, db: Database, actor: Manager):
    access(db, sid, actor, cohort_id=cid)
    scoped(db, Cohort, cid, sid)
    people = db.scalars(select(Participant).where(Participant.cohort_id == cid).order_by(Participant.joined_at))
    output = []
    for row in people:
        permissions = authorization_states(db, sid, row.id)
        output.append({**fields(row, "id", "code", "state", "joined_at"), "linked": row.user_id is not None,
                       "authorizations": {key: fields(value, "id", "status", "reviewer_id", "recorded_at")
                                          for key, value in permissions.items()}})
    return output


def add_authorization(db, study, actor, settings, data, kind, person=None):
    if not study.synthetic:
        fail("El registro de autorizaciones reales aún requiere revisión institucional", 403)
    item = Authorization(id=uuid4(), study_id=study.id, participant_id=person.id if person else None, kind=kind,
                         status=data.status, reviewer_id=actor.id)
    item.evidence = seal(settings, "research_authorization", item.id, {"reference": data.reference})
    db.add(item)
    db.flush()
    event(db, study.id, actor, "authorization_recorded", person.cohort_id if person else None,
          kind=kind, status=data.status)
    db.commit()
    return fields(item, "id", "kind", "status", "reviewer_id", "recorded_at")


@router.post("/studies/{sid}/authorization", status_code=201, dependencies=origin)
def institution_authorization(sid: UUID, data: AuthorizationInput, db: Database, actor: Manager, settings: Config):
    return add_authorization(db, access(db, sid, actor, lock=True), actor, settings, data, "institution")


@router.post("/studies/{sid}/cohorts/{cid}/participants/{pid}/authorizations/{kind}", status_code=201, dependencies=origin)
def person_authorization(sid: UUID, cid: UUID, pid: UUID, kind: str, data: AuthorizationInput,
                         db: Database, actor: Manager, settings: Config):
    study = access(db, sid, actor, lock=True, cohort_id=cid)
    scoped(db, Cohort, cid, sid)
    person = cohort_member(db, cid, pid)
    if kind not in {"assent", "representative"}:
        fail("Tipo de autorización desconocido", 422)
    return add_authorization(db, study, actor, settings, data, kind, person)


@router.post("/studies/{sid}/cohorts/{cid}/participants/{pid}/state", dependencies=origin)
def person_state(sid: UUID, cid: UUID, pid: UUID, data: ParticipantState, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True, cohort_id=cid)
    scoped(db, Cohort, cid, sid)
    person = cohort_member(db, cid, pid)
    if person.state == data.state:
        return fields(person, "id", "state")
    if data.state == "active" and (study.state in {"closed", "archived"} or data.reason != "verified" or not authorized(db, study, person)):
        fail("Verifica las tres autorizaciones antes de activar la participación")
    if data.state == "withdrawn" and data.reason == "verified":
        fail("Indica el motivo de retiro", 422)
    person.state = data.state
    event(db, sid, actor, "participant_state_changed", cid, participant=person.code, state=data.state, reason=data.reason)
    db.commit()
    return fields(person, "id", "state")


def open_instruments(study):
    if study.state in {"closed", "archived"}:
        fail("El estudio está cerrado")


@router.post("/studies/{sid}/instruments", status_code=201, dependencies=origin)
def instrument(sid: UUID, data: InstrumentInput, db: Database, actor: Manager):
    open_instruments(access(db, sid, actor, lock=True))
    item = Instrument(study_id=sid, **data.model_dump())
    db.add(item)
    db.flush()
    event(db, sid, actor, "instrument_created", instrument_id=str(item.id), kind=item.kind)
    db.commit()
    return fields(item, "id", "kind", "name")


def build_definition(kind, data):
    try:
        return normalized(kind, data)
    except ValueError as error:
        fail(str(error), 422)


@router.post("/studies/{sid}/instruments/{iid}/versions", status_code=201, dependencies=origin)
def new_version(sid: UUID, iid: UUID, data: VersionInput, db: Database, actor: Manager):
    open_instruments(access(db, sid, actor, lock=True))
    entry = scoped(db, Instrument, iid, sid)
    latest = db.scalar(select(func.max(Version.number)).where(Version.instrument_id == iid)) or 0
    row = Version(study_id=sid, instrument_id=iid, number=latest+1, synthetic=data.synthetic,
                  definition=build_definition(entry.kind, data))
    db.add(row)
    db.flush()
    event(db, sid, actor, "version_created", version_id=str(row.id), number=row.number)
    db.commit()
    return version_view(row)


@router.put("/studies/{sid}/versions/{vid}", dependencies=origin)
def edit_version(sid: UUID, vid: UUID, data: Definition, db: Database, actor: Manager):
    open_instruments(access(db, sid, actor, lock=True))
    row = scoped(db, Version, vid, sid)
    if row.state != "draft" or row.fingerprint:
        fail("Crea otra versión para cambiar un instrumento publicado")
    row.definition = build_definition(db.get(Instrument, row.instrument_id).kind, data)
    event(db, sid, actor, "version_draft_edited", version_id=str(vid))
    db.commit()
    return version_view(row)


@router.post("/studies/{sid}/versions/{vid}/state", dependencies=origin)
def version_state(sid: UUID, vid: UUID, data: VersionTransition, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True)
    open_instruments(study)
    row = scoped(db, Version, vid, sid)
    if row.state == data.state:
        return version_view(row)
    if VERSION_TRANSITIONS.get(row.state) != data.state and not (data.state == "retired" and row.state != "retired"):
        fail("La transición de instrumento no es válida")
    if data.state == "retired" and db.scalar(select(Application.id).where(
        Application.version_id == vid, Application.state == "open").limit(1)):
        fail("Cierra las aplicaciones abiertas antes de retirar la versión")
    if data.state == "pilot_ready":
        n = db.scalar(select(func.count()).select_from(ExpertReview).join(Expert).where(Expert.version_id == vid))
        if n != 5:
            fail("Registra las cinco revisiones completas antes de decidir la aptitud para piloto")
    if data.state == "piloted" and db.get(Instrument, row.instrument_id).kind == "paar" and not db.scalar(select(Application.id).where(
        Application.version_id == vid, Application.kind == "pilot", Application.state == "closed",
    ).limit(1)):
        fail("Cierra la aplicación piloto antes de registrar este estado")
    if data.state == "approved" and (row.synthetic or not study.synthetic):
        fail("La aprobación de instrumentos reales queda bloqueada hasta la revisión institucional", 403)
    if not row.fingerprint:
        row.fingerprint = sha256(json.dumps(row.definition, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    row.state = data.state
    event(db, sid, actor, "version_transition", version_id=str(vid), state=data.state, reference=data.reference)
    db.commit()
    return version_view(row)


@router.post("/studies/{sid}/versions/{vid}/experts", status_code=201, dependencies=origin)
def assign_expert(sid: UUID, vid: UUID, data: ExpertInput, db: Database, actor: Manager):
    open_instruments(access(db, sid, actor, lock=True))
    version = scoped(db, Version, vid, sid)
    existing = db.scalars(select(Expert).where(Expert.version_id == vid)).all()
    if version.state != "experts" or len(existing) >= 5 or any(row.code == data.code for row in existing):
        fail("La versión debe estar en juicio y admitir un código de experto nuevo")
    item = Expert(version_id=vid, code=data.code)
    db.add(item)
    db.flush()
    event(db, sid, actor, "expert_assigned", version_id=str(vid), code=item.code)
    db.commit()
    return fields(item, "id", "code")


@router.put("/studies/{sid}/versions/{vid}/experts/{eid}", dependencies=origin)
def submit_expert(sid: UUID, vid: UUID, eid: UUID, data: ExpertReviewInput, db: Database, actor: Analyst, settings: Config):
    study = access(db, sid, actor, "responses", lock=True)
    open_instruments(study)
    version = scoped(db, Version, vid, sid)
    assigned = db.get(Expert, eid)
    if not assigned or assigned.version_id != vid:
        fail("Evaluador no disponible", 404)
    if version.state != "experts" or db.get(ExpertReview, eid):
        fail("La ficha del evaluador ya está cerrada")
    scale = version.definition["expert_scale"]
    if set(data.ratings) != set(scale["criteria"]) or any(
        len(values) != len(version.definition["items"]) or any(not scale["minimum"] <= x <= scale["maximum"] for x in values)
        for values in data.ratings.values()
    ):
        fail("Cada criterio requiere una calificación válida por reactivo", 422)
    db.add(ExpertReview(expert_id=eid, reviewer_id=actor.id, payload=seal(settings, "research_expert", eid, data.model_dump())))
    event(db, sid, actor, "expert_review_recorded", version_id=str(vid), code=assigned.code)
    db.commit()
    return {"recorded": True}


def expert_results(db, version, settings, observations=False):
    scale = version.definition["expert_scale"]
    rows = db.execute(select(Expert, ExpertReview).outerjoin(ExpertReview).where(Expert.version_id == version.id)
                      .order_by(Expert.code)).all()
    values = [(judge, review, reveal(settings, "research_expert", judge.id, review.payload) if review else None)
              for judge, review in rows]
    return {
        "scale": scale,
        "experts": [{**fields(judge, "id", "code"), "complete": review is not None,
                     **({"review": data} if observations else {})} for judge, review, data in values],
        "results": [{"item": j+1, "criterion": criterion,
                     **aiken([data["ratings"][criterion][j] for _, _, data in values if data], scale["minimum"], scale["maximum"])}
                    for j in range(len(version.definition["items"])) for criterion in scale["criteria"]],
    }


@router.get("/studies/{sid}/versions/{vid}/experts")
def review_results(sid: UUID, vid: UUID, db: Database, actor: Analyst, settings: Config):
    access(db, sid, actor, "responses")
    version = scoped(db, Version, vid, sid)
    result = expert_results(db, version, settings, observations=True)
    event(db, sid, actor, "expert_reviews_read", version_id=str(vid))
    db.commit()
    return result

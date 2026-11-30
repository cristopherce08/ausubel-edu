from statistics import mean, stdev
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter
from sqlalchemy import select

from app.auth.dependencies import Config, Database
from app.research.access import Analyst, Manager, Student, access, authorized, event, fail, now, origin, scoped
from app.research.catalog import fields
from app.research.models import Application, ApplicationIncident, Cohort, Instrument, Participant, Response, ScientificEvent, Study, Version
from app.research.schema import ApplicationInput, ApplicationState, IncidentInput, MethodException, StudyState, Submission
from app.research.scoring import DIMENSIONS, alpha, checked_answers, paar, sus
from app.study.completion_models import Intervention, ProgramSlot
from app.study.private import reveal, seal


router = APIRouter(prefix="/research", tags=["Aplicaciones científicas"])
FLOW = {"draft": "preparation", "preparation": "validation", "validation": "pilot", "pilot": "ready",
        "ready": "pretest", "pretest": "intervention", "intervention": "posttest", "posttest": "closed", "closed": "archived"}
OPEN_PHASE = {"pilot": "pilot", "pretest": "pretest", "posttest": "posttest", "sus": "posttest"}
PUBLICATION = {"review", "experts", "pilot_ready", "piloted", "approved"}


def questionnaires(db, study_id, kind=None):
    stmt = select(Application).where(Application.study_id == study_id, Application.state != "void")
    return db.scalars(stmt.where(Application.kind == kind) if kind else stmt).all()


def app_rows(db, app_id):
    return db.scalars(select(Response).where(Response.application_id == app_id)).all()


def calendar(db, program_id):
    if not program_id:
        return []
    return db.scalars(select(ProgramSlot).where(ProgramSlot.program_id == program_id).order_by(ProgramSlot.number)).all()


def app_view(row):
    return fields(row, "id", "study_id", "cohort_id", "version_id", "kind", "state", "instructions", "opened_at", "closed_at")


def version_scoring(settings, row):
    if not row.grade:
        return None
    return reveal(settings, "research_score", row.id, row.grade)


def completion(row):
    return ("not_assigned" if row is None else "submitted" if row.submitted_at else
            "partial" if row.answered else "pending")


def response_items(row, settings):
    if not row.payload:
        return {}
    return {int(key): value for key, value in reveal(settings, "research_answers", row.id, row.payload).items()}


def number_items(version):
    return {uuid5(version.id, f"item:{n}"): n for n in range(1, len(version.definition["items"])+1)}


@router.post("/studies/{sid}/state", dependencies=origin)
def transition(sid: UUID, data: StudyState, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True)
    if study.state == data.state:
        return fields(study, "id", "state", "revision")
    if FLOW.get(study.state) != data.state:
        fail("La secuencia del protocolo requiere el estado anterior")
    target = data.state
    if not study.synthetic and target in {"pilot", "ready", "pretest", "intervention", "posttest", "closed"}:
        fail("El avance con participantes reales permanece bloqueado", 403)
    if target == "validation" and not db.scalar(select(Version.id).where(Version.study_id == sid, Version.state.in_(PUBLICATION))):
        fail("Prepara una versión para revisión antes de iniciar la validación")
    if target == "pilot" and not db.scalar(select(Version.id).join(Instrument).where(
        Version.study_id == sid, Version.state == "pilot_ready", Instrument.kind == "paar",
    )):
        fail("Hace falta una versión PAAR declarada apta tras el juicio de expertos")
    if target == "ready":
        pilot = questionnaires(db, sid, "pilot")
        if not pilot or not all(a.state == "closed" for a in pilot):
            fail("Cierra el piloto para revisar la confiabilidad")
        if not db.scalar(select(Version.id).join(Instrument).where(
            Version.study_id == sid, Instrument.kind == "paar", Version.state == "piloted",
        )):
            fail("Registra la revisión del piloto y su referencia en la versión")
    if target == "pretest":
        group = db.get(Intervention, study.program_id) if study.program_id else None
        slots = calendar(db, study.program_id)
        people = db.scalars(select(Participant).join(Cohort, Cohort.id == Participant.cohort_id).where(
            Participant.study_id == sid, Participant.state == "active", Cohort.track == "experimental")).all()
        if not group or group.status != "ready" or len(slots) != 12 or not any(authorized(db, study, p) for p in people):
            fail("Prepara las doce fechas y verifica las autorizaciones del grupo")
    if target == "intervention":
        pre = questionnaires(db, sid, "pretest")
        if not pre or any(item.state != "closed" for item in pre) or not any(
            response.submitted_at for item in pre for response in app_rows(db, item.id)
        ):
            fail("Cierra el pretest con al menos una respuesta presentada")
    slots = calendar(db, study.program_id) if target == "posttest" else []
    if target == "posttest":
        if len(slots) != 12 or any(item.status not in {"held", "cancelled"} for item in slots):
            fail("Verifica el cierre de las doce sesiones antes de habilitar el postest")
        if any(slot.status == "cancelled" for slot in slots) and not db.scalar(select(ScientificEvent.id).where(
            ScientificEvent.study_id == sid, ScientificEvent.action == "intervention_exception",
        ).limit(1)):
            fail("Las fechas canceladas requieren una excepción metodológica registrada")
    if target == "closed":
        post, usability = questionnaires(db, sid, "posttest"), questionnaires(db, sid, "sus")
        if not post or not usability or any(item.state != "closed" for item in [*post, *usability]):
            fail("Cierra postest y SUS antes de cerrar el estudio")
    study.state = target
    study.revision += 1
    event(db, sid, actor, "study_transition", state=target, revision=study.revision)
    db.commit()
    return fields(study, "id", "state", "revision")


@router.post("/studies/{sid}/intervention-exception", status_code=201, dependencies=origin)
def register_exception(sid: UUID, data: MethodException, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True)
    if not study.synthetic or study.owner_id != actor.id:
        fail("La excepción de demostración corresponde al responsable del estudio", 403)
    slots = calendar(db, study.program_id)
    if study.state != "intervention" or len(slots) != 12 or not any(
        slot.status == "cancelled" for slot in slots
    ) or any(slot.status == "scheduled" for slot in slots):
        fail("La excepción exige que las doce fechas tengan decisión final y exista una cancelación")
    event(db, sid, actor, "intervention_exception", reference=data.reference, reason=data.reason,
          cancelled_slots=[slot.number for slot in slots if slot.status == "cancelled"])
    db.commit()
    return {"recorded": True}


@router.get("/studies/{sid}/cohorts/{cid}/applications")
def applications(sid: UUID, cid: UUID, db: Database, actor: Manager):
    access(db, sid, actor, cohort_id=cid)
    scoped(db, Cohort, cid, sid)
    return [app_view(row) for row in db.scalars(select(Application).where(Application.study_id == sid,
                Application.cohort_id == cid).order_by(Application.opened_at.desc().nulls_last(), Application.id))]


@router.post("/studies/{sid}/cohorts/{cid}/applications", status_code=201, dependencies=origin)
def create_application(sid: UUID, cid: UUID, data: ApplicationInput, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True, cohort_id=cid)
    cohort = scoped(db, Cohort, cid, sid)
    version = scoped(db, Version, data.version_id, sid)
    instrument = db.get(Instrument, version.instrument_id)
    if not study.synthetic or cohort.kind != "demo":
        fail("Las aplicaciones reales permanecen bloqueadas", 403)
    if not version.synthetic or version.state not in PUBLICATION:
        fail("Publica una versión de demostración antes de preparar su aplicación")
    if data.kind != "demo" and study.state != OPEN_PHASE[data.kind]:
        fail("La aplicación corresponde a otra fase del protocolo")
    if data.kind == "demo" and study.state in {"closed", "archived"}:
        fail("El estudio está cerrado")
    if data.kind == "pilot" and (cohort.track != "pilot" or version.state != "pilot_ready"):
        fail("La aplicación piloto requiere la cohorte de ensayo piloto y una versión apta")
    if data.kind in {"pretest", "posttest", "sus"} and cohort.track != "experimental":
        fail("La medición requiere la cohorte de ensayo experimental")
    if instrument.kind not in ({"sus"} if data.kind == "sus" else {"paar", "sus"} if data.kind == "demo" else {"paar"}):
        fail("El tipo de instrumento no corresponde a esta aplicación", 422)
    if data.kind == "pretest" and version.state != "piloted":
        fail("Revisa la confiabilidad antes de preparar el pretest de demostración")
    if len(set(data.participant_ids)) != len(data.participant_ids):
        fail("No repitas participantes", 422)
    people = db.scalars(select(Participant).where(Participant.cohort_id == cid,
                                                 Participant.id.in_(data.participant_ids))).all()
    if len(people) != len(data.participant_ids) or not all(
        p.state == "active" and authorized(db, study, p) for p in people
    ):
        fail("Selecciona participantes activos y autorizados de la misma cohorte")
    if db.scalar(select(Application.id).where(Application.cohort_id == cid, Application.kind == data.kind,
                                              Application.state != "void")):
        fail("Ya existe una aplicación de este tipo en la cohorte")
    if data.kind in {"posttest", "sus"}:
        pretest = db.scalar(select(Application).where(Application.cohort_id == cid, Application.kind == "pretest",
                                                      Application.state == "closed"))
        if not pretest or pretest.state != "closed":
            fail("Cierra primero el pretest de la misma cohorte")
        if data.kind == "posttest" and pretest.version_id != version.id:
            fail("Las versiones difieren. El emparejamiento ordinario queda bloqueado")
        if data.kind == "posttest" and pretest.instructions != data.instructions:
            fail("Usa las mismas instrucciones de administración del pretest")
        if data.kind == "sus" and not db.scalar(select(Application.id).where(
            Application.cohort_id == cid, Application.kind == "posttest", Application.state == "closed",
        )):
            fail("Cierra primero el postest de la misma cohorte")
        if not set(data.participant_ids) <= {p.participant_id for p in app_rows(db, pretest.id)}:
            fail("Conserva los mismos códigos de participante del pretest")
    row = Application(study_id=sid, cohort_id=cid, actor_id=actor.id,
                      **data.model_dump(exclude={"participant_ids"}))
    db.add(row)
    db.flush()
    db.add_all([Response(application_id=row.id, cohort_id=cid, participant_id=p.id) for p in people])
    event(db, sid, actor, "application_prepared", cid, kind=row.kind, application_id=str(row.id))
    db.commit()
    return app_view(row)


@router.post("/studies/{sid}/cohorts/{cid}/applications/{aid}/state", dependencies=origin)
def application_state(sid: UUID, cid: UUID, aid: UUID, data: ApplicationState, db: Database, actor: Manager):
    study = access(db, sid, actor, lock=True, cohort_id=cid)
    scoped(db, Cohort, cid, sid)
    row = scoped(db, Application, aid, sid)
    if row.cohort_id != cid:
        fail("Aplicación no disponible", 404)
    if row.state == data.state:
        return app_view(row)
    if data.state not in {"prepared": {"open", "void"}, "open": {"closed", "void"}}.get(row.state, set()):
        fail("La aplicación ya tiene un cierre registrado")
    if data.state == "open":
        version = db.get(Version, row.version_id)
        candidates = app_rows(db, row.id)
        if (not study.synthetic or not version.synthetic or version.state not in PUBLICATION
                or (row.kind in OPEN_PHASE and study.state != OPEN_PHASE[row.kind])
                or study.state in {"closed", "archived"} or not all(
                    (person := db.get(Participant, x.participant_id)).state == "active" and authorized(db, study, person)
                    for x in candidates
                )):
            fail("Verifica la fase, versión y autorizaciones de todas las asignaciones")
        row.opened_at = now()
    else:
        row.closed_at = now()
    row.state = data.state
    event(db, sid, actor, "application_state_changed", cid, state=row.state, application_id=str(aid), reference=data.reference)
    db.commit()
    return app_view(row)


def student_assignments(db, actor_id):
    return db.execute(select(Application, Response, Study, Participant).select_from(Response)
                      .join(Application, Application.id == Response.application_id)
                      .join(Participant, Participant.id == Response.participant_id)
                      .join(Study, Study.id == Application.study_id)
                      .where(Participant.user_id == actor_id, Study.synthetic, Participant.state == "active",
                             Application.state.in_(("open", "closed")))).all()


def active_questionnaire(db, actor_id):
    return any(a.state == "open" and a.kind in {"pretest", "posttest"} and not r.submitted_at and authorized(db, s, p)
               for a, r, s, p in student_assignments(db, actor_id))


@router.get("/questionnaires")
def my_questionnaires(db: Database, actor: Student):
    return [{**app_view(a), "answered": r.answered, "submitted_at": r.submitted_at, "title": s.title}
            for a, r, s, p in student_assignments(db, actor.id) if authorized(db, s, p)]


def own_questionnaire(db, actor, aid, lock=False):
    if lock:
        study_id = db.scalar(select(Application.study_id).join(Response, Response.application_id == Application.id)
                             .join(Participant, Participant.id == Response.participant_id)
                             .where(Application.id == aid, Participant.user_id == actor.id))
        if study_id is not None:
            db.execute(select(Study.id).where(Study.id == study_id).with_for_update())
    for a, r, s, p in student_assignments(db, actor.id):
        if a.id == aid and authorized(db, s, p):
            return a, r, s, p
    fail("Cuestionario no disponible", 404)


def questionnaire_view(db, row, response, settings):
    version = db.get(Version, row.version_id)
    mapping = number_items(version)
    data = response_items(response, settings) if row.state == "open" and not response.submitted_at else {}
    return {**app_view(row), "revision": response.revision, "answered": response.answered,
            "submitted_at": response.submitted_at, "synthetic": version.synthetic, "version": version.number,
            "version_instructions": version.definition["instructions"],
            "options": version.definition["options"],
            "items": [{"id": item_id, "number": n, "text": version.definition["items"][n-1], "value": data.get(n)}
                      for item_id, n in mapping.items()]}


@router.get("/questionnaires/{aid}")
def read_questionnaire(aid: UUID, db: Database, actor: Student, settings: Config):
    row, response, study, person = own_questionnaire(db, actor, aid)
    event(db, study.id, actor, "questionnaire_read", person.cohort_id, application_id=str(aid))
    db.commit()
    return questionnaire_view(db, row, response, settings)


def persist_answers(db, row, response, data, actor, settings, submitted):
    if response.request_id == data.request_id:
        if data.version_id != row.version_id or bool(response.submitted_at) != submitted:
            fail("La clave de solicitud corresponde a otra operación")
        return
    if row.state != "open" or response.submitted_at or response.revision != data.revision:
        fail("El cuestionario está cerrado, presentado o cambió en otra pestaña")
    if row.version_id != data.version_id:
        fail("El cuestionario corresponde a otra versión", 422)
    version = db.get(Version, row.version_id)
    mapping = number_items(version)
    try:
        values = {mapping[entry.item_id]: entry.value for entry in data.answers}
        if len(values) != len(data.answers):
            raise ValueError("Hay reactivos duplicados")
        checked_answers(values, mapping.values(), range(1, 6), complete=submitted)
    except (KeyError, ValueError):
        fail("Verifica que cada reactivo y valor correspondan a esta versión y completa el envío", 422)
    response.revision += 1
    response.request_id = data.request_id
    response.answered = len(values)
    response.updated_at = now()
    response.payload = seal(settings, "research_answers", response.id, values)
    if submitted:
        function = paar if db.get(Instrument, version.instrument_id).kind == "paar" else sus
        result = function(values, version.definition.get("dimension_cuts")) if function is paar else function(values)
        response.grade = seal(settings, "research_score", response.id, result)
        response.submitted_at = response.updated_at
        event(db, row.study_id, actor, "questionnaire_submitted", row.cohort_id, application_id=str(row.id))
    db.commit()


@router.put("/questionnaires/{aid}", dependencies=origin)
def save_questionnaire(aid: UUID, data: Submission, db: Database, actor: Student, settings: Config):
    row, response, _, _ = own_questionnaire(db, actor, aid, lock=True)
    persist_answers(db, row, response, data, actor, settings, False)
    return questionnaire_view(db, row, response, settings)


@router.post("/questionnaires/{aid}/submit", dependencies=origin)
def send_questionnaire(aid: UUID, data: Submission, db: Database, actor: Student, settings: Config):
    row, response, _, _ = own_questionnaire(db, actor, aid, lock=True)
    persist_answers(db, row, response, data, actor, settings, True)
    return questionnaire_view(db, row, response, settings)


def pilot_summary(db, study, app, settings):
    rows = [(row, db.get(Participant, row.participant_id)) for row in app_rows(db, app.id)]
    accessible = [(row, person) for row, person in rows if person.state == "active" and authorized(db, study, person)]
    records = [response_items(row, settings) if row.submitted_at else {} for row, _ in accessible]
    return {"application_id": app.id, "state": app.state, "version_id": app.version_id, "assigned": len(rows),
            "withdrawn": sum(person.state == "withdrawn" for _, person in rows),
            "not_authorized": len(rows)-len(accessible), "global": alpha(records, range(1, 25)),
            "dimensions": {key: alpha(records, range(i*8+1, i*8+9)) for i, key in enumerate(DIMENSIONS)},
            "warnings": ["synthetic_pilot", "listwise_complete", "criterion_requires_methodological_review"]}


@router.get("/studies/{sid}/cohorts/{cid}/pilot")
def pilot(sid: UUID, cid: UUID, db: Database, actor: Analyst, settings: Config):
    study = access(db, sid, actor, "responses", cohort_id=cid)
    cohort = scoped(db, Cohort, cid, sid)
    if not study.synthetic or cohort.kind != "demo" or cohort.track != "pilot":
        fail("Cohorte piloto de demostración no disponible", 404)
    app = db.scalar(select(Application).where(Application.cohort_id == cid, Application.kind == "pilot", Application.state != "void"))
    if not app:
        return {"application_id": None}
    result = pilot_summary(db, study, app, settings)
    event(db, sid, actor, "pilot_results_read", cid)
    db.commit()
    return result


def scoped_application(db, sid, cid, aid):
    app = scoped(db, Application, aid, sid)
    if app.cohort_id != cid:
        fail("La aplicación no pertenece a esta cohorte", 404)
    return app


@router.get("/studies/{sid}/cohorts/{cid}/applications/{aid}/progress")
def application_progress(sid: UUID, cid: UUID, aid: UUID, db: Database, actor: Analyst, settings: Config):
    study = access(db, sid, actor, "responses", cohort_id=cid)
    app = scoped_application(db, sid, cid, aid)
    people = []
    scores = []
    for row in app_rows(db, aid):
        person = db.get(Participant, row.participant_id)
        allowed = authorized(db, study, person)
        people.append({"code": person.code, "status": completion(row) if allowed else "unavailable",
                       "answered": row.answered if allowed else None, "submitted_at": row.submitted_at if allowed else None})
        if allowed and app.kind == "sus" and app.state == "closed" and row.submitted_at:
            scores.append(version_scoring(settings, row)["sus"])
    entries = db.scalars(select(ApplicationIncident).where(ApplicationIncident.application_id == aid)
                         .order_by(ApplicationIncident.recorded_at.desc())).all()
    result = {"application": app_view(app), "assignments": people, "incidents": [
        {**fields(entry, "id", "kind", "recorded_at"), "note": reveal(settings, "research_incident", entry.id, entry.note)["note"]}
        for entry in entries
    ]}
    if app.kind == "sus" and app.state == "closed":
        average = mean(scores) if scores else None
        result["sus"] = {"valid": len(scores), "mean": average, "sd": stdev(scores) if len(scores) > 1 else None,
                         "meets_target": average > 68 if average is not None else None}
    event(db, sid, actor, "application_progress_read", cid, application_id=str(aid))
    db.commit()
    return result


@router.post("/studies/{sid}/cohorts/{cid}/applications/{aid}/incidents", status_code=201, dependencies=origin)
def application_incident(sid: UUID, cid: UUID, aid: UUID, data: IncidentInput,
                         db: Database, actor: Analyst, settings: Config):
    study = access(db, sid, actor, "responses", lock=True, cohort_id=cid)
    scoped_application(db, sid, cid, aid)
    if not study.synthetic:
        fail("Solo se registran incidencias de demostración", 403)
    row = ApplicationIncident(id=uuid4(), application_id=aid, actor_id=actor.id, kind=data.kind)
    row.note = seal(settings, "research_incident", row.id, {"note": data.note})
    db.add(row)
    event(db, sid, actor, "application_incident_recorded", cid, kind=row.kind, application_id=str(aid))
    db.commit()
    return fields(row, "id", "kind", "recorded_at")

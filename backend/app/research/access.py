from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy import select

from app.auth.dependencies import Database, check_origin, require_permission
from app.auth.models import UserAccount
from app.research.models import Authorization, Cohort, Participant, ScientificEvent, Study, StudyAccess


Manager = Annotated[UserAccount, Depends(require_permission("research:manage"))]
Analyst = Annotated[UserAccount, Depends(require_permission("research:responses"))]
Exporter = Annotated[UserAccount, Depends(require_permission("research:export"))]
Student = Annotated[UserAccount, Depends(require_permission("research:answer"))]
origin = [Depends(check_origin)]


def fail(message, status=409):
    raise HTTPException(status, message)


def access(db: Database, study_id: UUID, actor, capability="manage", *, lock=False, cohort_id=None, study_view=False):
    stmt = select(Study).where(Study.id == study_id)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    grant = db.get(StudyAccess, (study_id, actor.id))
    permitted = grant and (
        (grant.manage or grant.responses or grant.export) if capability == "view" else getattr(grant, capability)
    )
    if not row or not permitted or (
        grant.cohort_ids is not None and not study_view and str(cohort_id) not in grant.cohort_ids
    ):
        fail("Estudio no disponible", 404)
    return row


def event(db: Database, study_id, actor, action, cohort_id=None, **details):
    db.add(ScientificEvent(study_id=study_id, actor_id=actor.id, action=action, cohort_id=cohort_id, details=details))


def scoped(db: Database, entity, key, study_id):
    row = db.get(entity, key)
    if not row or row.study_id != study_id:
        fail("Recurso de investigación no disponible", 404)
    return row


def cohort_member(db: Database, cohort_id, participant_id):
    item = db.get(Participant, participant_id)
    if not item or item.cohort_id != cohort_id:
        fail("Participante no disponible en la cohorte", 404)
    return item


def now():
    return datetime.now(UTC)


def authorization_states(db: Database, study_id, participant_id=None):
    rows = db.scalars(select(Authorization).where(
        Authorization.study_id == study_id, Authorization.participant_id == participant_id,
    ).order_by(Authorization.recorded_at.desc(), Authorization.id.desc()))
    values = {}
    for row in rows:
        values.setdefault(row.kind, row)
    return values


def authorized(db: Database, study, participant):
    cohort = db.get(Cohort, participant.cohort_id)
    if not study.synthetic or cohort.kind != "demo" or participant.state == "withdrawn":
        return False
    institution = authorization_states(db, study.id).get("institution")
    person = authorization_states(db, study.id, participant.id)
    return institution is not None and institution.status == "verified" and all(
        person.get(key) is not None and person[key].status == "verified" for key in ("representative", "assent")
    )

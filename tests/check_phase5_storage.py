"""Comprueba cifrado, inmutabilidad y aislamiento en la base de prueba."""
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import engine
from app.research.applications import response_items
from app.research.models import Application, Authorization, Cohort, Participant, Response, Study, Version
from app.research.reports import clean_csv
from app.study.private import reveal


settings = get_settings()
with Session(engine) as db:
    response = db.scalar(select(Response).where(Response.submitted_at.is_not(None)).limit(1))
    assert response is not None and response.grade is not None
    original = response_items(response, settings)
    assert len(original) in (10, 24)
    assert json.dumps(original).encode() not in response.payload
    assert "rule" in reveal(settings, "research_score", response.id, response.grade)
    consent = db.scalar(select(Authorization).where(Authorization.status == "verified").limit(1))
    assert reveal(settings, "research_authorization", consent.id, consent.evidence)["reference"].encode() not in consent.evidence
    try:
        reveal(settings, "research_answers", uuid4(), response.payload)
    except HTTPException as error:
        assert error.status_code == 503
    else:
        raise AssertionError("La respuesta fue aceptada con un identificador distinto")

    def rejected(sql, values, expected):
        try:
            with db.begin_nested():
                db.execute(text(sql), values)
        except DBAPIError as error:
            assert error.orig.sqlstate == expected
        else:
            raise AssertionError("PostgreSQL aceptó una modificación prohibida")

    version = db.scalar(select(Version).where(Version.fingerprint.is_not(None)).limit(1))
    rejected("UPDATE research_versions SET definition = '{}'::jsonb WHERE id = :id", {"id": version.id}, "P0001")
    rejected("UPDATE research_responses SET revision = revision + 1 WHERE id = :id", {"id": response.id}, "P0001")
    app = db.scalar(select(Application).where(Application.cohort_id == response.cohort_id))
    other = db.scalar(select(Participant).where(Participant.cohort_id != response.cohort_id).limit(1))
    rejected("""INSERT INTO research_responses (id, cohort_id, application_id, participant_id, revision, answered)
                VALUES (:id, :cohort, :app, :person, 0, 0)""",
             {"id": uuid4(), "cohort": app.cohort_id, "app": app.id, "person": other.id}, "23503")
    assert db.scalar(select(Participant).join(Cohort, Cohort.id == Participant.cohort_id).join(
        Study, Study.id == Participant.study_id,
    ).where(Cohort.kind != "demo").limit(1)) is None
    restricted = ("=1+2", "+cmd", "-txt", "@sample", "  =1+2", "\ttext", "\rdata")
    assert all(clean_csv(cell).startswith("'") for cell in restricted)
    assert clean_csv(-5) == -5
    print(json.dumps({"profile": settings.app_profile, "encrypted_scientific_fields": True,
                      "published_version_immutable": True, "submitted_response_immutable": True,
                      "cross_cohort_database_rejected": True, "csv_formula_guard": True, "real_cohorts_empty": True}))

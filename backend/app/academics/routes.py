from secrets import token_hex
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, SecretStr, ValidationError
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError

from app.academics.access import Course, CurriculumContext, contexts, courses
from app.academics.models import Enrollment, Section, TeachingAssignment
from app.academics.records import Catalog, RECORDS, RecordInput
from app.auth.dependencies import CurrentUser, Database, check_origin, require_permission
from app.auth.models import AuditEvent, AuthSession, UserAccount
from app.auth.routes import Workspace
from app.auth.security import password_hasher


router = APIRouter(prefix="/academic", tags=["Gestión académica"])
Admin = Annotated[UserAccount, Depends(require_permission("academic:manage"))]
Teacher = Annotated[UserAccount, Depends(require_permission("academic:teach"))]
origin = [Depends(check_origin)]

CatalogValue = str | int | bool | None


class CatalogEntry(BaseModel):
    id: UUID
    values: dict[str, CatalogValue]


class ManagedAccount(BaseModel):
    id: UUID
    code: str
    role: Workspace
    active: bool


class AccountInput(BaseModel):
    role: Workspace
    active: bool = True


class CredentialInput(BaseModel):
    password: SecretStr = Field(min_length=16, max_length=128)


class NewAccount(AccountInput, CredentialInput):
    pass


class Roster(BaseModel):
    courses: list[Course]
    students: list[str]


def account_view(account: UserAccount) -> ManagedAccount:
    return ManagedAccount(id=account.id, code=account.code, role=account.role_key, active=account.is_active)


def record_view(entity: object, schema: type[RecordInput]) -> CatalogEntry:
    record = schema.model_validate(entity, from_attributes=True)
    return CatalogEntry(id=getattr(entity, "id"), values=record.model_dump(mode="json"))


def audit_commit(db: Database, actor: UserAccount, event: str) -> None:
    db.add(AuditEvent(event=event, actor_id=actor.id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Existe un registro duplicado o una relación académica incompatible") from None


@router.get("/catalog/{kind}")
def list_catalog(kind: Catalog, db: Database, _admin: Admin) -> list[CatalogEntry]:
    model, schema = RECORDS[kind]
    entries = db.scalars(select(model).order_by(model.id)).all()
    return [record_view(entry, schema) for entry in entries]


def save_record(kind: Catalog, payload: dict[str, CatalogValue], db: Database, actor: UserAccount, entry_id: UUID | None):
    model, schema = RECORDS[kind]
    try:
        data = schema.model_validate(payload).model_dump()
    except ValidationError:
        raise HTTPException(422, "Revisa los datos requeridos para este catálogo") from None

    if kind in {"enrollments", "teaching"}:
        # Account role edits and assignment changes share this transaction lock.
        db.execute(text("SELECT pg_advisory_xact_lock(30519, 3)"))
        role = "student" if kind == "enrollments" else "teacher"
        candidate = db.get(UserAccount, data[f"{role}_id"])
        if not candidate or candidate.role_key != role or not candidate.is_demo or (data["active"] and not candidate.is_active):
            raise HTTPException(422, "Selecciona una cuenta ficticia activa con el rol requerido")
    if kind in {"enrollments", "offerings"}:
        section = db.get(Section, data["section_id"])
        if not section:
            raise HTTPException(422, "Selecciona una sección existente")
        key = "period_id" if kind == "enrollments" else "grade_id"
        data[key] = getattr(section, key)

    if entry_id:
        entity = db.scalar(select(model).where(model.id == entry_id).with_for_update())
        if not entity:
            raise HTTPException(404, "Registro académico no disponible")
        if any(key.endswith("_id") and getattr(entity, key) != value for key, value in data.items()):
            raise HTTPException(409, "Conserva las relaciones históricas. Desactiva el registro y crea uno nuevo.")
        for key, value in data.items():
            setattr(entity, key, value)
    else:
        entity = model(**data)
        db.add(entity)
    audit_commit(db, actor, f"academic.{kind}.saved")
    return record_view(entity, schema)


@router.post("/catalog/{kind}", status_code=201, dependencies=origin)
def create_record(kind: Catalog, payload: dict[str, CatalogValue], db: Database, actor: Admin) -> CatalogEntry:
    return save_record(kind, payload, db, actor, None)


@router.put("/catalog/{kind}/{entry_id}", dependencies=origin)
def update_record(kind: Catalog, entry_id: UUID, payload: dict[str, CatalogValue], db: Database, actor: Admin) -> CatalogEntry:
    return save_record(kind, payload, db, actor, entry_id)


@router.get("/accounts")
def list_accounts(db: Database, _admin: Admin) -> list[ManagedAccount]:
    return [account_view(account) for account in db.scalars(
        select(UserAccount).where(UserAccount.is_demo).order_by(UserAccount.code)
    )]


@router.post("/accounts", status_code=201, dependencies=origin)
def create_account(data: NewAccount, db: Database, actor: Admin) -> ManagedAccount:
    prefix = {"student": "EST", "teacher": "DOC", "researcher": "INV", "admin": "ADM"}[data.role]
    account = UserAccount(
        code=f"{prefix}-{token_hex(8).upper()}", role_key=data.role,
        is_demo=True, is_active=data.active, password_hash=password_hasher.hash(data.password.get_secret_value()),
    )
    db.add(account)
    audit_commit(db, actor, "academic.account.created")
    return account_view(account)


def managed_account(db: Database, account_id: UUID) -> UserAccount:
    account = db.scalar(
        select(UserAccount).where(UserAccount.id == account_id, UserAccount.is_demo).with_for_update()
    )
    if not account:
        raise HTTPException(404, "Cuenta ficticia no disponible")
    return account


@router.put("/accounts/{account_id}", dependencies=origin)
def update_account(account_id: UUID, data: AccountInput, db: Database, actor: Admin) -> ManagedAccount:
    db.execute(text("SELECT pg_advisory_xact_lock(30519, 3)"))
    account = managed_account(db, account_id)
    if account.id == actor.id and (data.role != actor.role_key or not data.active):
        raise HTTPException(409, "Tu cuenta administrativa debe conservar su rol y permanecer activa")
    if data.role != account.role_key:
        enrolled = db.scalar(select(Enrollment.id).where(Enrollment.student_id == account.id).limit(1))
        assigned = db.scalar(select(TeachingAssignment.id).where(TeachingAssignment.teacher_id == account.id).limit(1))
        if enrolled or assigned:
            raise HTTPException(409, "Esta cuenta conserva relaciones académicas de su rol")
    if data.role != account.role_key or not data.active:
        db.execute(delete(AuthSession).where(AuthSession.user_id == account.id))
    account.role_key, account.is_active = data.role, data.active
    audit_commit(db, actor, "academic.account.updated")
    return account_view(account)


@router.put("/accounts/{account_id}/password", dependencies=origin)
def reset_password(account_id: UUID, data: CredentialInput, db: Database, actor: Admin) -> ManagedAccount:
    account = managed_account(db, account_id)
    account.password_hash = password_hasher.hash(data.password.get_secret_value())
    db.execute(delete(AuthSession).where(AuthSession.user_id == account.id))
    audit_commit(db, actor, "academic.account.password_reset")
    return account_view(account)


@router.get("/courses")
def my_courses(db: Database, user: CurrentUser) -> list[Course]:
    return courses(db, user)


@router.get("/contexts")
def academic_contexts(db: Database, user: CurrentUser) -> list[CurriculumContext]:
    return contexts(db, user)


@router.get("/sections/{section_id}/roster")
def roster(section_id: UUID, db: Database, user: Teacher) -> Roster:
    assigned_courses = courses(db, user, section_id)
    if not assigned_courses:
        raise HTTPException(404, "Grupo no disponible")
    students = db.scalars(
        select(UserAccount.code).join(Enrollment, Enrollment.student_id == UserAccount.id)
        .where(Enrollment.section_id == section_id, Enrollment.active, UserAccount.is_active, UserAccount.is_demo,
               UserAccount.role_key == "student").order_by(UserAccount.code)
    )
    return Roster(courses=assigned_courses, students=list(students))

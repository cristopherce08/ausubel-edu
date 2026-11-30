from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import delete, select

from app.auth.dependencies import Config, CurrentUser, Database, check_origin, check_permission
from app.auth.models import AuditEvent, AuthSession, UserAccount
from app.auth.security import (
    charge_login_attempt,
    digest,
    dummy_hash,
    password_hasher,
    refund_successful_attempt,
    start_session,
    verify_password,
)


Workspace = Literal["student", "teacher", "researcher", "admin"]
router = APIRouter()
auth = APIRouter(prefix="/auth", tags=["Autenticación"])


class LoginInput(BaseModel):
    code: str = Field(min_length=3, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9-]+$")
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


class AccountView(BaseModel):
    code: str
    role: Workspace
    is_demo: bool

    @classmethod
    def from_model(cls, account: UserAccount) -> "AccountView":
        return cls(code=account.code, role=account.role_key, is_demo=account.is_demo)


@auth.post("/login", dependencies=[Depends(check_origin)])
def login(data: LoginInput, request: Request, response: Response, db: Database, settings: Config) -> AccountView:
    reserved_window = charge_login_attempt(db, data.code, datetime.now(UTC))
    if reserved_window is None:
        raise HTTPException(429, "Demasiados intentos. Espera unos minutos antes de volver a intentar.")

    user = db.scalar(
        select(UserAccount).where(
            UserAccount.code == data.code,
            UserAccount.is_active.is_(True),
            UserAccount.is_demo.is_(True),
        ).with_for_update()
    )
    password = data.password.get_secret_value()
    valid_password = verify_password(password, user.password_hash if user else dummy_hash)
    if user is None or not valid_password:
        db.add(AuditEvent(event="auth.login_failed"))
        db.commit()
        raise HTTPException(401, "El código o la contraseña no coinciden")

    if password_hasher.check_needs_rehash(user.password_hash):
        user.password_hash = password_hasher.hash(password)
    refund_successful_attempt(db, data.code, reserved_window)
    token = start_session(db, user, settings.session_ttl_minutes, request.cookies.get(settings.cookie_name))
    account = AccountView.from_model(user)
    db.add(AuditEvent(event="auth.login", actor_id=user.id))
    db.commit()

    response.set_cookie(
        settings.cookie_name,
        token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
        path="/",
    )
    return account


@auth.get("/me")
def me(user: CurrentUser) -> AccountView:
    return AccountView.from_model(user)


@auth.post("/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(request: Request, db: Database, settings: Config) -> Response:
    token = request.cookies.get(settings.cookie_name)
    if token:
        actor_id = db.scalar(
            delete(AuthSession).where(AuthSession.token_hash == digest(token)).returning(AuthSession.user_id)
        )
        if actor_id is not None:
            db.add(AuditEvent(event="auth.logout", actor_id=actor_id))
        db.commit()
    response = Response(status_code=204)
    response.delete_cookie(
        settings.cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return response


@router.get("/workspaces/{workspace}", tags=["Espacios de trabajo"])
def workspace_access(workspace: Workspace, db: Database, user: CurrentUser) -> AccountView:
    check_permission(db, user, f"workspace:{workspace}")
    return AccountView.from_model(user)


router.include_router(auth)

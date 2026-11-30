from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import APIKeyCookie
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import AuditEvent, AuthSession, RolePermission, UserAccount
from app.auth.security import digest
from app.config import Settings, get_settings
from app.db import get_db


Database = Annotated[Session, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]
SessionToken = Annotated[
    str | None, Security(APIKeyCookie(name=get_settings().cookie_name, auto_error=False))
]


def check_origin(request: Request, settings: Config) -> None:
    if request.headers.get("origin") != settings.app_origin:
        raise HTTPException(403, "Origen no permitido")


def current_user(token: SessionToken, db: Database) -> UserAccount:
    if not token:
        raise HTTPException(401, "Inicia sesión para continuar")
    user = db.scalar(
        select(UserAccount)
        .join(AuthSession, AuthSession.user_id == UserAccount.id)
        .where(
            AuthSession.token_hash == digest(token),
            AuthSession.expires_at > datetime.now(UTC),
            UserAccount.is_active.is_(True),
            UserAccount.is_demo.is_(True),
        )
    )
    if user is None:
        raise HTTPException(401, "Inicia sesión para continuar")
    return user


CurrentUser = Annotated[UserAccount, Depends(current_user)]


def check_permission(db: Session, user: UserAccount, permission: str) -> None:
    if db.get(RolePermission, (user.role_key, permission)) is None:
        db.add(AuditEvent(event="permission.denied", actor_id=user.id))
        db.commit()
        raise HTTPException(403, "Tu cuenta no tiene acceso a este recurso")


def require_permission(permission: str) -> Callable[..., UserAccount]:
    def permission_dependency(db: Database, user: CurrentUser) -> UserAccount:
        check_permission(db, user, permission)
        return user

    return permission_dependency

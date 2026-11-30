"""Carga exclusivamente las cuatro cuentas ficticias de la fase inicial."""
import sys

from pydantic import Field, SecretStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth.models import UserAccount
from app.auth.routes import LoginInput, Workspace
from app.auth.security import password_hasher, verify_password
from app.db import engine


class DemoAccount(LoginInput):
    role: Workspace
    password: SecretStr = Field(min_length=20, max_length=128)


EXPECTED_ACCOUNTS = {
    "DEMO-EST": "student",
    "DEMO-DOC": "teacher",
    "DEMO-INV": "researcher",
    "DEMO-ADM": "admin",
}


def main() -> None:
    try:
        accounts = TypeAdapter(list[DemoAccount]).validate_json(sys.stdin.read(16_384))
    except ValidationError:
        raise SystemExit("El archivo de credenciales ficticias no tiene el formato esperado") from None
    if len(accounts) != len(EXPECTED_ACCOUNTS) or {item.code: item.role for item in accounts} != EXPECTED_ACCOUNTS:
        raise SystemExit("El archivo debe contener las cuatro cuentas ficticias esperadas")

    with Session(engine) as db, db.begin():
        for item in sorted(accounts, key=lambda account: account.code):
            password = item.password.get_secret_value()
            db.execute(
                insert(UserAccount)
                .values(code=item.code, password_hash=password_hasher.hash(password), role_key=item.role, is_demo=True)
                .on_conflict_do_nothing(index_elements=[UserAccount.code])
            )
            existing = db.scalar(select(UserAccount).where(UserAccount.code == item.code))
            if not (
                existing and existing.is_demo and existing.is_active and existing.role_key == item.role
                and verify_password(password, existing.password_hash)
            ):
                raise SystemExit(f"La cuenta {item.code} ya existe con una configuración diferente")
    print("Cuatro cuentas ficticias disponibles.")


if __name__ == "__main__":
    main()

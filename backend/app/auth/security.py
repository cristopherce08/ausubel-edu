from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth.models import AuthSession, LoginThrottle, UserAccount


password_hasher = PasswordHasher(time_cost=3, memory_cost=65_536, parallelism=2, type=Type.ID)
dummy_hash = password_hasher.hash(token_urlsafe(32))


def verify_password(password: str, encoded: str) -> bool:
    try:
        return password_hasher.verify(encoded, password)
    except (InvalidHashError, VerificationError):
        return False


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def login_bucket(code: str) -> str:
    return f"code:{digest(code)[:3]}"


def charge_login_attempt(db: Session, code: str, now: datetime) -> datetime | None:
    windows = (("global", 60, timedelta(minutes=1)), (login_bucket(code), 8, timedelta(minutes=5)))
    for key, limit, duration in windows:
        db.execute(
            insert(LoginThrottle)
            .values(bucket=key, window_start=now, attempts=0)
            .on_conflict_do_nothing()
        )
        bucket = db.execute(select(LoginThrottle).where(LoginThrottle.bucket == key).with_for_update()).scalar_one()
        if now >= bucket.window_start + duration:
            bucket.window_start = now
            bucket.attempts = 0
        if bucket.attempts >= limit:
            db.commit()
            return None
        bucket.attempts += 1
    window_start = bucket.window_start
    db.commit()
    return window_start


def refund_successful_attempt(db: Session, code: str, reserved_window: datetime) -> None:
    db.execute(
        update(LoginThrottle)
        .where(
            LoginThrottle.bucket == login_bucket(code),
            LoginThrottle.window_start == reserved_window,
            LoginThrottle.attempts > 0,
        )
        .values(attempts=LoginThrottle.attempts - 1)
    )


def start_session(db: Session, user: UserAccount, ttl: int, previous_token: str | None) -> str:
    now = datetime.now(UTC)
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    if previous_token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == digest(previous_token)))
    token = token_urlsafe(32)
    db.add(AuthSession(token_hash=digest(token), user_id=user.id, expires_at=now + timedelta(minutes=ttl)))
    return token

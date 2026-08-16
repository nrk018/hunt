from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.orm import Session as DB

from hunt.config import get_settings
from hunt.models import EmailToken, Session, User, utcnow

ph = PasswordHasher()
ACCESS_COOKIE = "hunt_access"
REFRESH_COOKIE = "hunt_refresh"
CSRF_HEADER = "x-hunt-client"


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def encode_access(user_id: uuid.UUID) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "exp": now + timedelta(seconds=settings.access_ttl_seconds),
        "iat": now,
    }
    return jwt.encode(payload, settings.app_secret, algorithm="HS256")


def decode_access(token: str) -> uuid.UUID | None:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.app_secret, algorithms=["HS256"])
        if payload.get("type") != "access":
            return None
        return uuid.UUID(payload["sub"])
    except jwt.PyJWTError:
        return None


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def create_session(db: DB, user: User, user_agent: str = "") -> tuple[str, str]:
    settings = get_settings()
    refresh = new_refresh_token()
    family = uuid.uuid4()
    row = Session(
        user_id=user.id,
        token_hash=sha256(refresh),
        family_id=family,
        expires_at=utcnow() + timedelta(seconds=settings.refresh_ttl_seconds),
        user_agent=user_agent[:400],
    )
    db.add(row)
    access = encode_access(user.id)
    return access, refresh


def rotate_refresh(db: DB, refresh: str) -> tuple[User, str, str] | None:
    settings = get_settings()
    token_hash = sha256(refresh)
    row = db.query(Session).filter(Session.token_hash == token_hash).one_or_none()
    if row is None:
        return None
    if row.revoked_at is not None or row.expires_at < utcnow():
        db.query(Session).filter(Session.family_id == row.family_id).update(
            {Session.revoked_at: utcnow()}
        )
        return None
    user = db.get(User, row.user_id)
    if user is None:
        return None
    row.revoked_at = utcnow()
    new_refresh = new_refresh_token()
    db.add(
        Session(
            user_id=user.id,
            token_hash=sha256(new_refresh),
            family_id=row.family_id,
            expires_at=utcnow() + timedelta(seconds=settings.refresh_ttl_seconds),
            user_agent=row.user_agent,
        )
    )
    return user, encode_access(user.id), new_refresh


def revoke_family(db: DB, user_id: uuid.UUID, family_id: uuid.UUID | None = None) -> None:
    q = db.query(Session).filter(Session.user_id == user_id, Session.revoked_at.is_(None))
    if family_id:
        q = q.filter(Session.family_id == family_id)
    q.update({Session.revoked_at: utcnow()})


def issue_email_token(db: DB, user: User, purpose: str, ttl_hours: int = 24) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(
        EmailToken(
            user_id=user.id,
            token_hash=sha256(raw),
            purpose=purpose,
            expires_at=utcnow() + timedelta(hours=ttl_hours),
        )
    )
    return raw


def consume_email_token(db: DB, raw: str, purpose: str) -> User | None:
    row = (
        db.query(EmailToken)
        .filter(EmailToken.token_hash == sha256(raw), EmailToken.purpose == purpose)
        .one_or_none()
    )
    if row is None or row.expires_at < utcnow():
        return None
    user = db.get(User, row.user_id)
    db.delete(row)
    return user


def cookie_kwargs() -> dict:
    settings = get_settings()
    return {
        "httponly": True,
        "secure": settings.cookie_secure or not settings.is_dev,
        "samesite": "lax",
        "path": "/",
    }


def sign_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())

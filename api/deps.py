from __future__ import annotations

from fastapi import Cookie, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from hunt.auth import ACCESS_COOKIE, CSRF_HEADER, decode_access
from hunt.db import get_db
from hunt.models import User


def db_dep(db: Session = Depends(get_db)) -> Session:
    return db


def current_user(
    db: Session = Depends(get_db),
    hunt_access: str | None = Cookie(default=None, alias=ACCESS_COOKIE),
    authorization: str | None = Header(default=None),
) -> User:
    token = hunt_access
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(401, "Not signed in")
    uid = decode_access(token)
    if uid is None:
        raise HTTPException(401, "Session expired")
    user = db.get(User, uid)
    if user is None:
        raise HTTPException(401, "Account missing")
    return user


def csrf_guard(x_hunt_client: str | None = Header(default=None, alias=CSRF_HEADER)) -> None:
    if x_hunt_client not in {"web", "extension"}:
        raise HTTPException(403, "Missing client header")

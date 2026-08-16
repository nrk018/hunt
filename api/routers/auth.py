from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from api.deps import csrf_guard, current_user, db_dep
from hunt.auth import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    consume_email_token,
    cookie_kwargs,
    create_session,
    hash_password,
    issue_email_token,
    revoke_family,
    rotate_refresh,
    verify_password,
)
from hunt.config import get_settings
from hunt.hunt_run import active_profile
from hunt.models import User, utcnow
from hunt.quota import quota_snapshot
from hunt.seed import maybe_log_email

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupIn(BaseModel):
    email: EmailStr
    password: str
    name: str = ""
    home_country: str = "IN"
    home_city: str = ""


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ResetIn(BaseModel):
    email: EmailStr


class ResetConfirm(BaseModel):
    token: str
    password: str


class VerifyIn(BaseModel):
    token: str


class PrefsIn(BaseModel):
    name: str | None = None
    home_country: str | None = None
    home_city: str | None = None
    prefs: dict | None = None


def _set_session(response: Response, access: str, refresh: str) -> None:
    settings = get_settings()
    kw = cookie_kwargs()
    response.set_cookie(ACCESS_COOKIE, access, max_age=settings.access_ttl_seconds, **kw)
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=settings.refresh_ttl_seconds, **kw)


def _profile_ready(db: Session, user: User) -> bool:
    profile = active_profile(db, user.id)
    data = (profile.data or {}) if profile else {}
    return bool(data.get("skills") or data.get("target_roles") or data.get("experience"))


def _user_out(db: Session, user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "home_country": user.home_country,
        "home_city": user.home_city,
        "prefs": user.prefs or {},
        "email_verified": user.email_verified_at is not None,
        "profile_ready": _profile_ready(db, user),
        "quota": quota_snapshot(db, user),
    }


@router.post("/signup", dependencies=[Depends(csrf_guard)])
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(db_dep)):
    existing = db.query(User).filter(User.email == body.email.lower()).one_or_none()
    if existing:
        raise HTTPException(409, "Email already registered")
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        name=body.name,
        home_country=body.home_country.upper()[:8],
        home_city=body.home_city,
        prefs={"target_roles": [], "target_locations": [], "notification_threshold": 80},
    )
    db.add(user)
    db.flush()
    token = issue_email_token(db, user, "verify")
    link = f"{get_settings().public_web_url}/verify?token={token}"
    maybe_log_email("verify", user.email, link)
    access, refresh = create_session(db, user, request.headers.get("user-agent", ""))
    _set_session(response, access, refresh)
    return _user_out(db, user)


@router.post("/login", dependencies=[Depends(csrf_guard)])
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(db_dep)):
    user = db.query(User).filter(User.email == body.email.lower()).one_or_none()
    if user is None or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    access, refresh = create_session(db, user, request.headers.get("user-agent", ""))
    _set_session(response, access, refresh)
    out = _user_out(db, user)
    if request.headers.get("x-hunt-client") == "extension":
        out["access_token"] = access
    return out


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(db_dep)):
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(401, "No refresh cookie")
    rotated = rotate_refresh(db, raw)
    if rotated is None:
        raise HTTPException(401, "Refresh expired")
    user, access, new_refresh = rotated
    _set_session(response, access, new_refresh)
    return _user_out(db, user)


@router.post("/logout", dependencies=[Depends(csrf_guard)])
def logout(request: Request, response: Response, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    revoke_family(db, user.id)
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    return _user_out(db, user)


@router.patch("/me", dependencies=[Depends(csrf_guard)])
def update_me(body: PrefsIn, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    if body.name is not None:
        user.name = body.name
    if body.home_country is not None:
        user.home_country = body.home_country.upper()[:8]
    if body.home_city is not None:
        user.home_city = body.home_city
    if body.prefs is not None:
        merged = dict(user.prefs or {})
        merged.update(body.prefs)
        user.prefs = merged
    return _user_out(db, user)


@router.post("/verify", dependencies=[Depends(csrf_guard)])
def verify(body: VerifyIn, db: Session = Depends(db_dep)):
    user = consume_email_token(db, body.token, "verify")
    if user is None:
        raise HTTPException(400, "Invalid or expired token")
    user.email_verified_at = utcnow()
    return {"ok": True}


@router.post("/forgot", dependencies=[Depends(csrf_guard)])
def forgot(body: ResetIn, db: Session = Depends(db_dep)):
    user = db.query(User).filter(User.email == body.email.lower()).one_or_none()
    if user:
        token = issue_email_token(db, user, "reset")
        link = f"{get_settings().public_web_url}/reset?token={token}"
        maybe_log_email("reset", user.email, link)
    return {"ok": True}


@router.post("/reset", dependencies=[Depends(csrf_guard)])
def reset(body: ResetConfirm, db: Session = Depends(db_dep)):
    user = consume_email_token(db, body.token, "reset")
    if user is None:
        raise HTTPException(400, "Invalid or expired token")
    user.password_hash = hash_password(body.password)
    revoke_family(db, user.id)
    return {"ok": True}

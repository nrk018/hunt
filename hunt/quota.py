from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session as DB

from hunt.models import CreditLedger, Plan, UsageEvent, User, utcnow

FREE_MONTHLY = 10


class Paywall(HTTPException):
    def __init__(self, quota: dict):
        super().__init__(
            status_code=402,
            detail={
                "code": "quota_exceeded",
                "message": "Free searches used up. Subscribe or buy a credit pack.",
                "quota": quota,
            },
        )


def _month_elapsed(start) -> bool:
    return utcnow() - start >= timedelta(days=30)


def quota_snapshot(db: DB, user: User) -> dict:
    plan = db.get(Plan, user.plan_code) or db.get(Plan, "free")
    if _month_elapsed(user.free_period_start):
        user.free_period_start = utcnow()
        user.free_used = 0
    sub_allowance = plan.monthly_allowance if user.plan_code != "free" else 0
    if user.plan_code != "free" and user.sub_period_start and _month_elapsed(user.sub_period_start):
        user.sub_period_start = utcnow()
        user.sub_used = 0
    free_remaining = max(0, FREE_MONTHLY - user.free_used) if user.plan_code == "free" else 0
    # paid plans still keep a small free bucket unused; they use sub_allowance
    if user.plan_code != "free":
        free_remaining = 0
    sub_remaining = max(0, sub_allowance - user.sub_used) if user.plan_code != "free" else 0
    return {
        "plan": user.plan_code,
        "plan_name": plan.name if plan else "Free",
        "alerts": bool(plan.alerts) if plan else False,
        "watchlist_limit": plan.watchlist_limit if plan else 5,
        "free_remaining": free_remaining,
        "free_limit": FREE_MONTHLY if user.plan_code == "free" else 0,
        "sub_remaining": sub_remaining,
        "sub_limit": sub_allowance,
        "credits": user.credits,
        "email_verified": user.email_verified_at is not None,
    }


def consume_search(db: DB, user: User, kind: str = "hunt_run") -> dict:
    snap = quota_snapshot(db, user)
    source = ""
    if snap["sub_remaining"] > 0:
        user.sub_used += 1
        source = "subscription"
    elif snap["free_remaining"] > 0:
        user.free_used += 1
        source = "free"
    elif user.credits > 0:
        user.credits -= 1
        db.add(CreditLedger(user_id=user.id, delta=-1, reason=kind))
        source = "credits"
    else:
        raise Paywall(snap)
    db.add(UsageEvent(user_id=user.id, kind=kind, source=source))
    db.flush()
    return quota_snapshot(db, user)

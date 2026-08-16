from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import csrf_guard, current_user, db_dep
from hunt.billing import (
    apply_webhook,
    create_pack_order,
    create_subscription_checkout,
    dev_activate_plan,
    dev_grant_pack,
    razorpay_enabled,
    verify_webhook,
)
from hunt.config import get_settings
from hunt.models import CreditPack, Plan, User
from hunt.quota import quota_snapshot

router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutIn(BaseModel):
    plan_code: str = "pro"


class PackIn(BaseModel):
    pack_code: str = "pack20"


@router.get("/catalog")
def catalog(db: Session = Depends(db_dep), user: User = Depends(current_user)):
    plans = db.query(Plan).all()
    packs = db.query(CreditPack).all()
    return {
        "quota": quota_snapshot(db, user),
        "razorpay_enabled": razorpay_enabled(),
        "plans": [
            {
                "code": p.code,
                "name": p.name,
                "monthly_allowance": p.monthly_allowance,
                "alerts": p.alerts,
                "watchlist_limit": p.watchlist_limit,
                "price_paise": p.price_paise,
            }
            for p in plans
        ],
        "packs": [{"code": p.code, "searches": p.searches, "price_paise": p.price_paise} for p in packs],
    }


@router.post("/subscribe", dependencies=[Depends(csrf_guard)])
def subscribe(body: CheckoutIn, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    if user.email_verified_at is None and razorpay_enabled():
        raise HTTPException(403, "Verify your email before checkout")
    plan = db.get(Plan, body.plan_code)
    if plan is None or plan.code == "free":
        raise HTTPException(400, "Unknown plan")
    checkout = create_subscription_checkout(user, plan)
    if checkout.get("mode") == "dev_stub" and get_settings().is_dev:
        dev_activate_plan(db, user, plan)
        checkout["activated"] = True
        checkout["quota"] = quota_snapshot(db, user)
    return checkout


@router.post("/pack", dependencies=[Depends(csrf_guard)])
def buy_pack(body: PackIn, db: Session = Depends(db_dep), user: User = Depends(current_user)):
    if user.email_verified_at is None and razorpay_enabled():
        raise HTTPException(403, "Verify your email before checkout")
    pack = db.get(CreditPack, body.pack_code)
    if pack is None:
        raise HTTPException(400, "Unknown pack")
    order = create_pack_order(user, pack)
    if order.get("mode") == "dev_stub" and get_settings().is_dev:
        dev_grant_pack(db, user, pack)
        order["granted"] = True
        order["quota"] = quota_snapshot(db, user)
    return order


@router.post("/webhook")
async def webhook(request: Request, db: Session = Depends(db_dep)):
    body = await request.body()
    sig = request.headers.get("X-Razorpay-Signature", "")
    if not verify_webhook(body, sig):
        raise HTTPException(400, "Bad signature")
    payload = json.loads(body.decode() or "{}")
    apply_webhook(db, payload)
    return {"ok": True}

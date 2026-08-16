from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from typing import Any

import httpx
from sqlalchemy.orm import Session as DB

from hunt.config import get_settings
from hunt.models import CreditLedger, CreditPack, Plan, ProcessedWebhook, Subscription, User, utcnow


def razorpay_enabled() -> bool:
    s = get_settings()
    return bool(s.razorpay_key_id and s.razorpay_key_secret)


def _auth() -> tuple[str, str]:
    s = get_settings()
    return s.razorpay_key_id, s.razorpay_key_secret


def verify_webhook(body: bytes, signature: str) -> bool:
    secret = get_settings().razorpay_webhook_secret
    if not secret:
        return get_settings().is_dev
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def create_subscription_checkout(user: User, plan: Plan) -> dict[str, Any]:
    if not razorpay_enabled():
        return {
            "mode": "dev_stub",
            "key_id": "rzp_test_stub",
            "subscription_id": None,
            "plan_code": plan.code,
            "amount_paise": plan.price_paise,
            "message": "Razorpay keys missing — set RAZORPAY_KEY_ID to enable live checkout.",
        }
    key, secret = _auth()
    payload = {
        "plan_id": plan.razorpay_plan_id,
        "total_count": 12,
        "quantity": 1,
        "customer_notify": 1,
        "notes": {"user_id": str(user.id), "plan_code": plan.code},
    }
    if not plan.razorpay_plan_id:
        return {
            "mode": "dev_stub",
            "key_id": key,
            "plan_code": plan.code,
            "amount_paise": plan.price_paise,
            "message": "Create a Razorpay Plan and set plans.razorpay_plan_id.",
        }
    with httpx.Client(auth=(key, secret), timeout=20) as client:
        r = client.post("https://api.razorpay.com/v1/subscriptions", json=payload)
        r.raise_for_status()
        data = r.json()
    return {
        "mode": "razorpay",
        "key_id": key,
        "subscription_id": data["id"],
        "plan_code": plan.code,
        "amount_paise": plan.price_paise,
    }


def create_pack_order(user: User, pack: CreditPack) -> dict[str, Any]:
    if not razorpay_enabled():
        return {
            "mode": "dev_stub",
            "key_id": "rzp_test_stub",
            "order_id": f"order_dev_{pack.code}_{user.id.hex[:8]}",
            "amount_paise": pack.price_paise,
            "pack_code": pack.code,
            "searches": pack.searches,
        }
    key, secret = _auth()
    payload = {
        "amount": pack.price_paise,
        "currency": "INR",
        "receipt": f"pack_{pack.code}_{user.id.hex[:8]}",
        "notes": {"user_id": str(user.id), "pack_code": pack.code},
    }
    with httpx.Client(auth=(key, secret), timeout=20) as client:
        r = client.post("https://api.razorpay.com/v1/orders", json=payload)
        r.raise_for_status()
        data = r.json()
    return {
        "mode": "razorpay",
        "key_id": key,
        "order_id": data["id"],
        "amount_paise": pack.price_paise,
        "pack_code": pack.code,
        "searches": pack.searches,
    }


def apply_webhook(db: DB, payload: dict[str, Any]) -> None:
    event_id = str(payload.get("event") or "") + ":" + str(
        payload.get("payload", {}).get("payment", {}).get("entity", {}).get("id")
        or payload.get("payload", {}).get("subscription", {}).get("entity", {}).get("id")
        or payload.get("created_at")
    )
    if db.get(ProcessedWebhook, event_id):
        return
    event = payload.get("event", "")
    notes = _notes(payload)
    user = None
    if notes.get("user_id"):
        try:
            user = db.get(User, uuid.UUID(str(notes["user_id"])))
        except ValueError:
            user = None
    if event in {"subscription.activated", "subscription.charged"} and user:
        plan_code = notes.get("plan_code") or "pro"
        plan = db.get(Plan, plan_code) or db.get(Plan, "pro")
        user.plan_code = plan.code if plan else "pro"
        user.sub_period_start = utcnow()
        user.sub_used = 0
        sub_id = (
            payload.get("payload", {}).get("subscription", {}).get("entity", {}).get("id")
        )
        db.add(
            Subscription(
                user_id=user.id,
                plan_code=user.plan_code,
                razorpay_subscription_id=sub_id,
                status="active",
            )
        )
    elif event in {"subscription.cancelled", "subscription.completed"} and user:
        user.plan_code = "free"
    elif event == "payment.captured":
        payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
        pay_id = payment.get("id")
        if pay_id and db.query(CreditLedger).filter(CreditLedger.razorpay_payment_id == pay_id).first():
            db.add(ProcessedWebhook(event_id=event_id, event_type=event))
            return
        pack_code = (payment.get("notes") or {}).get("pack_code") or notes.get("pack_code")
        pack = db.get(CreditPack, pack_code) if pack_code else None
        uid = (payment.get("notes") or {}).get("user_id") or notes.get("user_id")
        if uid and user is None:
            try:
                user = db.get(User, uuid.UUID(str(uid)))
            except ValueError:
                user = None
        if user and pack:
            user.credits += pack.searches
            db.add(
                CreditLedger(
                    user_id=user.id,
                    delta=pack.searches,
                    reason=f"pack:{pack.code}",
                    razorpay_payment_id=pay_id,
                )
            )
    db.add(ProcessedWebhook(event_id=event_id, event_type=event))


def _notes(payload: dict[str, Any]) -> dict[str, str]:
    entity = (
        payload.get("payload", {}).get("subscription", {}).get("entity")
        or payload.get("payload", {}).get("payment", {}).get("entity")
        or {}
    )
    notes = entity.get("notes") or {}
    if isinstance(notes, str):
        try:
            notes = json.loads(notes)
        except json.JSONDecodeError:
            notes = {}
    return {str(k): str(v) for k, v in notes.items()}


def dev_grant_pack(db: DB, user: User, pack: CreditPack) -> None:
    """Local-only: simulate a successful pack purchase when Razorpay is not configured."""
    user.credits += pack.searches
    db.add(CreditLedger(user_id=user.id, delta=pack.searches, reason=f"dev_pack:{pack.code}"))


def dev_activate_plan(db: DB, user: User, plan: Plan) -> None:
    user.plan_code = plan.code
    user.sub_period_start = utcnow()
    user.sub_used = 0
    db.add(Subscription(user_id=user.id, plan_code=plan.code, status="active"))

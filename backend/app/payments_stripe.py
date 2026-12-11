"""Stripe card payments for web orders (Payment Element + PaymentIntents).

Keys are files, never env vars or git: STRIPE_KEYS_DIR (default /run/secrets/stripe, mounted read-only from
/home/ubuntu/hoodoo-secrets/stripe) holds

    test_secret_key / test_publishable_key      sandbox (sk_test_ / pk_test_)
    live_secret_key / live_publishable_key      real money (sk_live_ / pk_live_), added when the store opens
    test_webhook_secret / live_webhook_secret   optional (whsec_), for /api/stripe/webhook

Live mode is used only when BOTH the live key files exist AND Forge's "Live card payments" switch
(mfg_store_settings.live_payments_enabled) is on. Otherwise the sandbox keys are used. Going live is:
drop the live key files in the folder and flip the switch. No code change.

Talks to the Stripe REST API with urllib so the image needs no new package. Card data never touches this
server: the browser sends it straight to Stripe through the Payment Element.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

API = "https://api.stripe.com/v1"
PREFIX = {"test": ("sk_test_", "pk_test_"), "live": ("sk_live_", "pk_live_")}


class StripeError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def keys_dir() -> Path:
    return Path(os.environ.get("STRIPE_KEYS_DIR") or "/run/secrets/stripe")


def _read(name: str) -> str | None:
    p = keys_dir() / name
    try:
        v = p.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return v or None


def _keys(mode: str) -> tuple[str, str] | None:
    sk, pk = _read(f"{mode}_secret_key"), _read(f"{mode}_publishable_key")
    want_sk, want_pk = PREFIX[mode]
    # rk_ (restricted keys) are accepted for the secret too.
    sk_ok = bool(sk) and (sk.startswith(want_sk) or sk.startswith(want_sk.replace("sk_", "rk_")))
    if not (sk_ok and pk and pk.startswith(want_pk)):
        return None
    return sk, pk


def live_switch_on(db: Session) -> bool:
    from app.mfg.commerce_models import MfgStoreSettings

    row = db.get(MfgStoreSettings, 1)
    return bool(row and row.live_payments_enabled)


def active(db: Session) -> dict[str, Any] | None:
    """{mode, secret, publishable} for the keys in use, or None when card payments are off."""
    if live_switch_on(db):
        k = _keys("live")
        if k:
            return {"mode": "live", "secret": k[0], "publishable": k[1]}
    k = _keys("test")
    if k:
        return {"mode": "test", "secret": k[0], "publishable": k[1]}
    return None


def status_summary(db: Session) -> str:
    a = active(db)
    if not a:
        return "not_configured"
    return "live" if a["mode"] == "live" else "test_mode"


def public_config(db: Session) -> dict[str, Any]:
    a = active(db)
    if not a:
        return {"enabled": False, "mode": None, "publishable_key": None}
    return {"enabled": True, "mode": a["mode"], "publishable_key": a["publishable"], "currency": "usd"}


def _flatten(data: dict[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for k, v in data.items():
        key = f"{prefix}[{k}]" if prefix else k
        if isinstance(v, dict):
            out += _flatten(v, key)
        elif isinstance(v, (list, tuple)):
            for i, item in enumerate(v):
                out.append((f"{key}[{i}]", str(item)))
        elif v is not None:
            out.append((key, str(v).lower() if isinstance(v, bool) else str(v)))
    return out


def call(secret: str, method: str, path: str, data: dict[str, Any] | None = None, idempotency_key: str | None = None) -> dict[str, Any]:
    body = urllib.parse.urlencode(_flatten(data or {})).encode() if data is not None else None
    req = urllib.request.Request(f"{API}{path}", data=body, method=method)
    req.add_header("Authorization", f"Bearer {secret}")
    req.add_header("Stripe-Version", "2024-06-20")
    if body is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    if idempotency_key:
        req.add_header("Idempotency-Key", idempotency_key)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode()).get("error") or {}
        except Exception:  # noqa: BLE001
            err = {}
        raise StripeError(err.get("message") or f"Payment provider error ({e.code}).", 402 if e.code == 402 else 502) from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise StripeError("Can't reach the payment provider right now. Nothing was charged. Please try again.") from e


def cents(amount: Decimal) -> int:
    return int((Decimal(amount) * 100).quantize(Decimal("1")))


def create_intent(a: dict[str, Any], order, number: str, email: str | None) -> dict[str, Any]:
    amount = cents(order.total)
    data: dict[str, Any] = {
        "amount": amount,
        "currency": "usd",
        "payment_method_types": ["card"],
        "description": f"Hoodoo AK order {number}",
        "metadata": {"order_id": str(order.id), "order_number": number, "source": "hoodooak-store"},
    }
    if email and a["mode"] == "live":
        data["receipt_email"] = email
    # Same order + same amount reuses the same intent even if the request is retried.
    return call(a["secret"], "POST", "/payment_intents", data, idempotency_key=f"hak-order-{order.id}-{amount}-{a['mode']}")


def retrieve_intent(a: dict[str, Any], intent_id: str) -> dict[str, Any]:
    return call(a["secret"], "GET", f"/payment_intents/{urllib.parse.quote(intent_id)}")


def secret_for_mode(mode: str) -> str | None:
    k = _keys(mode)
    return k[0] if k else None


def verify_webhook(payload: bytes, sig_header: str, tolerance: int = 300) -> dict[str, Any]:
    """Check a Stripe-Signature header against test/live webhook secrets. Raises StripeError(400) if none match."""
    parts: dict[str, list[str]] = {}
    for item in (sig_header or "").split(","):
        k, _, v = item.strip().partition("=")
        parts.setdefault(k, []).append(v)
    ts = (parts.get("t") or [""])[0]
    sigs = parts.get("v1") or []
    if not ts.isdigit() or not sigs or abs(time.time() - int(ts)) > tolerance:
        raise StripeError("Bad signature", 400)
    for mode in ("live", "test"):
        secret = _read(f"{mode}_webhook_secret")
        if not secret:
            continue
        expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
        if any(hmac.compare_digest(expected, s) for s in sigs):
            event = json.loads(payload.decode())
            event["_verified_mode"] = mode
            return event
    raise StripeError("Bad signature", 400)

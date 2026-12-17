"""Pay a loft (HHIO) invoice online by card, through the same Stripe account and keys as the Hoodoo AK store.

Every invoice has a private pay link, https://heres-hopin-it-opens.com/pay/<token> (64 random hex characters,
no login needed), put in the invoice email, My Loft and the HHIO app. Test (sandbox) or live mode follows the
store's own switch (see app/payments_stripe.py): live only when the live key files exist AND Forge's
"Live card payments" switch is on.

A payment is recorded only after the server asks Stripe for the PaymentIntent (never on the browser's word):
on return from the card form (/verify), on the next view of the pay page, or by the Stripe webhook when one is
configured. Each PaymentIntent is recorded once (unique loft.payments.stripe_intent_id).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from app import payments_stripe as ps
from app.loft import billing as bl

HHIO_BASE = "https://heres-hopin-it-opens.com"
SOURCE = "hhio-invoice"
TOKEN_RE = re.compile(r"^[0-9a-f]{64}$")


class PayError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def pay_url(inv: dict | None) -> str | None:
    if not inv or not inv.get("pay_token") or inv.get("status") in ("draft", "void"):
        return None
    return f"{HHIO_BASE}/pay/{inv['pay_token']}"


def payable(db: Session, inv: dict | None) -> bool:
    """True when this invoice can be paid online now."""
    return bool(inv and inv["status"] in ("open", "partial") and inv["balance_cents"] > 0 and ps.active(db))


def online_url(db: Session, inv: dict | None) -> str | None:
    """The pay link, only when paying online is possible (card payments on and a balance due)."""
    return pay_url(inv) if payable(db, inv) else None


def by_token(db: Session, token: str) -> dict | None:
    if not TOKEN_RE.match(token or ""):
        return None
    iid = db.execute(text("SELECT id FROM loft.invoices WHERE pay_token = :t AND status NOT IN ('draft')"), {"t": token}).scalar()
    return bl.invoice(db, iid) if iid else None


def start(db: Session, inv: dict, email: str | None = None) -> dict:
    """Create (or reuse) the PaymentIntent for the invoice's current balance. Returns what the card form needs."""
    a = ps.active(db)
    if not a:
        raise PayError("Online card payment isn't turned on. Please pay at the loft, or call us.")
    db.execute(text("SELECT id FROM loft.invoices WHERE id = :i FOR UPDATE"), {"i": inv["id"]})
    inv = bl.invoice(db, inv["id"])
    if inv["status"] == "void":
        raise PayError("This invoice was cancelled.")
    if inv["status"] == "paid" or inv["balance_cents"] <= 0:
        raise PayError("This invoice is already paid.")
    amount = int(inv["balance_cents"])
    pi = None
    try:
        if inv.get("pay_intent_id") and inv.get("pay_mode") == a["mode"]:
            old = ps.retrieve_intent(a, inv["pay_intent_id"])
            if old.get("status") in ("requires_payment_method", "requires_confirmation", "requires_action") and int(old.get("amount") or 0) == amount:
                pi = old
            elif old.get("status") == "succeeded":
                if apply(db, inv["id"], old, a["mode"]):
                    raise PayError("A card payment on this invoice just went through. Reload the page to see the new balance.")
        if pi is None:
            data = {"amount": amount, "currency": "usd", "payment_method_types": ["card"],
                    "description": f"Here's Hopin It Opens invoice {inv['invoice_number']}",
                    "metadata": {"invoice_id": str(inv["id"]), "invoice_number": inv["invoice_number"], "source": SOURCE}}
            if email and a["mode"] == "live":
                data["receipt_email"] = email
            pi = ps.call(a["secret"], "POST", "/payment_intents", data,
                         idempotency_key=f"hhio-inv-{inv['id']}-{amount}-{inv['paid_cents']}-{a['mode']}")
    except ps.StripeError as e:
        db.rollback()
        raise PayError(str(e), e.status) from e
    db.execute(text("UPDATE loft.invoices SET pay_intent_id = :p, pay_mode = :m WHERE id = :i"), {"p": pi["id"], "m": a["mode"], "i": inv["id"]})
    db.commit()
    return {"client_secret": pi["client_secret"], "publishable_key": a["publishable"], "mode": a["mode"],
            "amount_cents": amount, "amount": bl.money(amount), "invoice_number": inv["invoice_number"]}


def apply(db: Session, iid: int, pi: dict, mode: str) -> bool:
    """Record a succeeded PaymentIntent as a payment on the invoice (once). Commits. True when this call recorded it."""
    meta = pi.get("metadata") or {}
    if meta.get("invoice_id") != str(iid) or meta.get("source") != SOURCE or pi.get("status") != "succeeded":
        return False
    got = int(pi.get("amount_received") or 0)
    if got <= 0:
        return False
    when = datetime.fromtimestamp(int(pi.get("created") or 0) or datetime.now(timezone.utc).timestamp(), tz=timezone.utc)
    label = "Stripe test mode, no real money" if mode != "live" else "Stripe"
    row = db.execute(text("""INSERT INTO loft.payments (invoice_id, amount_cents, method, received_on, reference, notes, recorded_by, stripe_intent_id)
                             VALUES (:i, :a, 'online', :d, :r, :n, 'Online payment', :pi)
                             ON CONFLICT (stripe_intent_id) WHERE stripe_intent_id IS NOT NULL DO NOTHING RETURNING id"""),
                     {"i": iid, "a": got, "d": when.date(), "r": pi["id"][:120], "n": f"Paid online by card ({label})", "pi": pi["id"]}).first()
    if not row:
        db.commit()
        return False
    bl._set_paid_status(db, iid)
    bl._inv_event(db, iid, "payment", f"{bl.money(got)} paid online by card ({label}), {pi['id']}")
    db.commit()
    try:
        inv = bl.invoice(db, iid)
        from app.hhio import emails as em
        em.on_payment(row[0])
        em.alert("alert_paid", f"Invoice {inv['invoice_number']} paid online: {bl.money(got)}" + (" (TEST)" if mode != "live" else ""),
                        [("Customer", inv.get("customer") or ""), ("Paid", bl.money(got)), ("Balance now", bl.money(inv["balance_cents"])),
                         ("Stripe", pi["id"])], link=f"https://forge.hoodooak.com/loft/invoices/{iid}")
    except Exception:  # noqa: BLE001
        pass
    return True


def verify(db: Session, inv: dict, intent_id: str | None = None) -> bool:
    """Ask Stripe about the invoice's PaymentIntent and record it if it succeeded."""
    pid = intent_id or inv.get("pay_intent_id")
    if not pid or not inv.get("pay_mode"):
        return False
    if intent_id and intent_id != inv.get("pay_intent_id"):
        return False
    secret = ps.secret_for_mode(inv["pay_mode"])
    if not secret:
        return False
    try:
        pi = ps.retrieve_intent({"secret": secret}, pid)
    except ps.StripeError:
        return False
    return apply(db, inv["id"], pi, inv["pay_mode"])


def from_webhook(db: Session, pi: dict, mode: str) -> bool:
    meta = pi.get("metadata") or {}
    if meta.get("source") != SOURCE or not str(meta.get("invoice_id") or "").isdigit():
        return False
    return apply(db, int(meta["invoice_id"]), pi, mode)

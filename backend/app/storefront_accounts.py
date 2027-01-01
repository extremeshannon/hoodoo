"""Storefront customer accounts: open signup with email verification, profile, measurements, password change.

Anyone can create an account. When email is configured, an account must confirm its email before it can
place an order; staff-created accounts (Forge "Customer can sign in") count as confirmed.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, oauth2_scheme, user_from_bearer_or_session
from app.mailer import base_url, mail_enabled
from app.models import User
from app.schemas import Token
from app import forgeid
from app.security import create_access_token, hash_password
from app.storefront_models import CustomerProfile

router = APIRouter(prefix="/api/store/account", tags=["storefront-account"])

SUIT_MEASUREMENTS = ("neck", "chest", "waist", "hips", "torso", "sleeve", "bicep", "thigh", "inseam", "outseam")
VERIFY_HOURS = 72


def _sha(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def profile_for(db: Session, user_id, *, create: bool = True) -> CustomerProfile | None:
    row = db.get(CustomerProfile, user_id)
    if row is None and create:
        row = CustomerProfile(user_id=user_id, address={}, measurements={})
        db.add(row)
        db.flush()
    return row


def measurements_complete(db: Session, user_id) -> bool:
    row = db.get(CustomerProfile, user_id)
    vals = ((row.measurements or {}).get("values") or {}) if row else {}
    return row is not None and all(vals.get(k) for k in SUIT_MEASUREMENTS) and bool((row.measurements or {}).get("fit"))


def email_confirmed(db: Session, user: User) -> bool:
    """Signup accounts confirm by email. Accounts with no profile row were made by staff."""
    row = db.get(CustomerProfile, user.id)
    if row is None or row.verify_token_sha256 is None:
        return True
    return row.email_verified_at is not None


def send_verification(row: CustomerProfile, user: User, background: BackgroundTasks, *, first: bool = False) -> bool:
    """Email a confirm link: the welcome email when the account is new, a plain confirm email when resent."""
    if not mail_enabled():
        return False
    from app.store_mail import send as sm

    raw = secrets.token_urlsafe(32)
    row.verify_token_sha256 = _sha(raw)
    row.verify_sent_at = datetime.now(UTC)
    link = f"{base_url()}/portal-verify.html?token={raw}"
    sm.queue(background, "account_welcome" if first else "email_confirm", user.email,
             {"name": (user.full_name or "").split(" ")[0], "link": link, "hours": VERIFY_HOURS}, ref=f"user:{user.id}")
    return True


# ---------------------------------------------------------------- schemas


class RegisterIn(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=160)
    email: EmailStr
    password: str = Field(..., min_length=12, max_length=128)
    phone: str | None = Field(None, max_length=40)
    marketing: bool = False
    website: str | None = Field(None, max_length=200)  # honeypot


class AddressIn(BaseModel):
    line1: str = Field("", max_length=120)
    line2: str = Field("", max_length=120)
    city: str = Field("", max_length=80)
    region: str = Field("", max_length=40)
    postal: str = Field("", max_length=20)
    country: str = Field("US", max_length=2)


class ProfileIn(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=160)
    phone: str | None = Field(None, max_length=40)
    company: str | None = Field(None, max_length=160)
    address: AddressIn = Field(default_factory=AddressIn)
    marketing: bool = False


class MeasurementsIn(BaseModel):
    unit: str = Field("in", pattern="^(in|cm)$")
    fit: str = Field(..., min_length=1, max_length=40)
    values: dict[str, float]
    notes: str | None = Field(None, max_length=1000)


class PasswordIn(BaseModel):
    current: str = Field(..., min_length=1, max_length=128)
    new: str = Field(..., min_length=12, max_length=128)


class VerifyIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=200)


def account_out(db: Session, user: User) -> dict[str, Any]:
    row = profile_for(db, user.id)
    db.commit()
    m = row.measurements or {}
    return {
        "email": user.email, "full_name": user.full_name or "", "phone": row.phone or "", "company": row.company or "",
        "address": row.address or {}, "marketing": row.marketing_opt_in,
        "email_confirmed": email_confirmed(db, user), "mail_enabled": mail_enabled(),
        "measurements": m, "measurements_complete": measurements_complete(db, user.id),
        "measurements_updated_at": row.measurements_updated_at.isoformat() if row.measurements_updated_at else None,
        "suit_fields": list(SUIT_MEASUREMENTS),
    }


# ---------------------------------------------------------------- routes


@router.post("/register", response_model=Token, status_code=201)
def register(body: RegisterIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)) -> Token:
    from app.routers.storefront import _limit

    if body.website:
        raise HTTPException(status_code=400, detail="Could not create the account.")
    _limit(request, "register", 5)
    from app import spamguard

    if spamguard.content_reasons({"name": body.full_name})[0] >= spamguard.THRESHOLD:
        raise HTTPException(status_code=400, detail="Please enter your real name.")
    email = str(body.email).lower().strip()
    if db.scalar(select(User.id).where(User.email == email)) or forgeid.email_in_use(email):
        raise HTTPException(status_code=409, detail="An account already uses that email. Sign in, or use Forgot password.")
    user = User(email=email, hashed_password=hash_password(body.password), full_name=body.full_name.strip(), role="customer")
    db.add(user)
    db.flush()
    forgeid.user_created(user)
    row = CustomerProfile(user_id=user.id, phone=(body.phone or "").strip() or None, marketing_opt_in=body.marketing, address={}, measurements={})
    db.add(row)
    if not send_verification(row, user, background, first=True):
        row.email_verified_at = None  # no mail server yet: nothing to confirm with, so ordering is not blocked
    from app.shared_customers import link_login
    link_login(db, user, body.phone, note="Signed up on hoodooak.com")
    db.commit()
    request.session["uid"] = str(user.id)
    request.session["role"] = user.role
    request.session["cv"] = user.credential_version
    return Token(access_token=create_access_token(user.id, {"role": user.role, "cv": user.credential_version}))


@router.post("/verify")
def verify(body: VerifyIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    row = db.scalar(select(CustomerProfile).where(CustomerProfile.verify_token_sha256 == _sha(body.token.strip())))
    if row is None:
        raise HTTPException(status_code=400, detail="That confirmation link isn’t valid. Sign in and send a new one.")
    if row.email_verified_at is None:
        if row.verify_sent_at and row.verify_sent_at < datetime.now(UTC) - timedelta(hours=VERIFY_HOURS):
            raise HTTPException(status_code=400, detail="That confirmation link has expired. Sign in and send a new one.")
        row.email_verified_at = datetime.now(UTC)
        db.commit()
    return {"ok": True}


@router.post("/verify/resend")
def resend(request: Request, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    from app.routers.storefront import _limit

    _limit(request, "verify-resend", 3)
    row = profile_for(db, user.id)
    if row.email_verified_at is not None or row.verify_token_sha256 is None:
        db.commit()
        return {"sent": False, "confirmed": True}
    sent = send_verification(row, user, background)
    db.commit()
    return {"sent": sent, "confirmed": False}


@router.get("")
def get_account(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    return account_out(db, user)


@router.get("/together")
def together(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Everything on the customer's shared record besides store orders: orders and invoices made in Forge, and their
    rigs, jobs and invoices at the HHIO parachute loft. Empty until the login is linked to a customer."""
    from app import shared_customers as shared
    from app.hhio import service as hs

    if shared.linked_id(db, user) is None:
        return {"linked": False, "orders": [], "invoices": [], "rigs": [], "jobs": []}
    me = hs.my_loft(db, user)
    d = lambda v: v.isoformat() if v else None  # noqa: E731
    invoices = [{"number": i["number"], "from": "Hoodoo", "date": d(i["issued"]), "due": d(i["due"]), "total": f"{i['total']:.2f}",
                 "balance": f"{i['balance']:.2f}", "status": i["state"], "pdf": f"/api/store/account/invoices/{i['number']}.pdf", "pay": None}
                for i in me["hoodoo"]["invoices"]]
    invoices += [{"number": i["invoice_number"], "from": "Parachute Loft", "date": d(i["issued_on"]), "due": d(i["due_date"]),
                  "total": f"{i['amount_cents'] / 100:.2f}", "balance": f"{i['balance_cents'] / 100:.2f}", "status": i["st"][0],
                  "pdf": f"/api/store/account/invoices/{i['invoice_number']}.pdf", "pay": i.get("pay_url")} for i in me["invoices"]]
    return {"linked": True, "invoices": invoices,
            "orders": [{"number": o["number"], "date": d(o["created"]), "items": o["what"], "status": o["status"], "payment": o["payment"]}
                       for o in me["hoodoo"]["orders"]],
            "rigs": [{"label": r["label"], "container": r["container"], "reserve_due": d(r["reserve_due"])} for r in me["rigs"]],
            "jobs": [{"number": w["no"], "rig": w.get("rig_label"), "services": w["service_labels"], "date": d(w["created_at"]),
                      "status": w.get("stage_name") or w["st"][0]} for w in me["orders"]]}


PDF_LINK_SECONDS = 900  # a phone app opens the PDF in a browser sheet, which can't send the app's sign-in


def _pdf_signer():
    from itsdangerous import URLSafeTimedSerializer

    from app.config import get_settings

    return URLSafeTimedSerializer(get_settings().jwt_secret, salt="customer-invoice-pdf")


def _pdf(data: bytes | None, number: str):
    from fastapi.responses import Response

    if not data:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{number}.pdf"',
                                                                 "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"})


@router.get("/invoices/{number}.pdf")
def invoice_file(number: str, request: Request, db: Session = Depends(get_db), token: str | None = Depends(oauth2_scheme)):
    from app import shared_customers as shared

    user = user_from_bearer_or_session(db, token, request.session)  # opened as a link, so the cookie counts too
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in again.")
    return _pdf(shared.invoice_pdf_bytes(db, user, number), number)


@router.get("/invoice-link/{signed}")
def invoice_file_link(signed: str, db: Session = Depends(get_db)):
    """The PDF behind a link the phone apps were just given. Good for a few minutes, for one invoice and its own customer."""
    from itsdangerous import BadSignature

    from app import shared_customers as shared

    try:
        uid, cv, number = _pdf_signer().loads(signed, max_age=PDF_LINK_SECONDS)
        user = db.get(User, uuid.UUID(uid))
    except (BadSignature, ValueError, TypeError) as exc:
        raise HTTPException(status_code=404, detail="This link has expired. Open the invoice in the app again.") from exc
    if user is None or not user.is_active or int(user.credential_version or 0) != cv:
        raise HTTPException(status_code=404, detail="This link has expired. Open the invoice in the app again.")
    return _pdf(shared.invoice_pdf_bytes(db, user, number), number)


@router.get("/invoices/{number}")
def invoice_detail(number: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    """One invoice, Hoodoo or loft, for the phone apps."""
    from app import shared_customers as shared

    view = shared.invoice_view(db, user, number)
    if view is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    signed = _pdf_signer().dumps([str(user.id), int(user.credential_version or 0), view["number"]])
    return {**view, "pdf": f"/api/store/account/invoice-link/{signed}"}


@router.put("")
def put_account(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    row = profile_for(db, user.id)
    user.full_name = body.full_name.strip()
    row.phone = (body.phone or "").strip() or None
    row.company = (body.company or "").strip() or None
    row.address = body.address.model_dump()
    row.marketing_opt_in = body.marketing
    db.commit()
    return account_out(db, user)


@router.put("/measurements")
def put_measurements(body: MeasurementsIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    vals = {k: round(float(v), 1) for k, v in body.values.items() if k in SUIT_MEASUREMENTS and v}
    lo, hi = (8, 80) if body.unit == "in" else (20, 205)
    bad = [k for k, v in vals.items() if not lo <= v <= hi]
    if bad:
        raise HTTPException(status_code=400, detail="Check these measurements: " + ", ".join(bad))
    row = profile_for(db, user.id)
    row.measurements = {"kind": "suit", "unit": body.unit, "fit": body.fit, "values": vals, "notes": (body.notes or "").strip()}
    row.measurements_updated_at = datetime.now(UTC)
    db.commit()
    return account_out(db, user)


@router.post("/password", response_model=Token)
def change_password(body: PasswordIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Token:
    from app.routers.storefront import _limit

    _limit(request, "password-change", 8)
    if not forgeid.current_password_ok(user, body.current):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your current password is incorrect.")
    user.hashed_password = hash_password(body.new)
    user.credential_version += 1  # signs out every other device
    forgeid.password_set(user)
    db.commit()
    from app.password_reset_mail import queue_password_changed

    queue_password_changed(background, user, "from your account page")
    request.session["uid"] = str(user.id)
    request.session["role"] = user.role
    request.session["cv"] = user.credential_version
    return Token(access_token=create_access_token(user.id, {"role": user.role, "cv": user.credential_version}))


class DeleteIn(BaseModel):
    confirm: bool = False


@router.post("/delete")
def delete_account(body: DeleteIn, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The Hoodoo phone app's Delete my account. Same effect as the HHIO app's: one sign-in, removed everywhere."""
    if not body.confirm:
        raise HTTPException(422, "Confirm to delete the account.")
    from app.hhio import site

    name, email = forgeid.delete_own_account(db, user)
    site._notify(f"Website account deleted: {name}", [("Name", name), ("Email", email), ("Deleted in", "the Hoodoo phone app")],
                 None, background)
    return {"deleted": True}

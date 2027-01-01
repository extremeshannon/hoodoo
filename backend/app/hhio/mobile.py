"""JSON API for the Here's Hopin It Opens customer phone app (/api/hhio/*).

Same rules as the website portal (app/hhio/site.py, app/hhio/service.py): a customer sees only the loft customer record
linked to their own login, and only once it is "linked" (an email that matched an existing customer waits for staff).
Log in with the shared token login, POST /api/auth/token. Every field sent back is picked here on purpose, so staff-only
columns (notes, rigger details, internal ids of other people) never leave the server.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.hhio import service as hs
from app.hhio import site
from app import spamguard
from app.loft import service as sv
from app.models import User
from app.security import create_access_token

from app.hhio.intake import STAGES  # noqa: E402

router = APIRouter(prefix="/hhio", tags=["hhio-mobile"])
DB = Annotated[Session, Depends(get_db)]
Me = Annotated[User, Depends(get_current_user)]


def _d(v):
    return v.isoformat() if isinstance(v, date) else v


def _rig(r: dict) -> dict:
    return {
        "id": r["id"], "label": r["label"], "container": r["container"], "container_sn": r["container_sn"],
        "main": r["main_name"], "reserve": r["reserve_name"], "reserve_sn": r.get("reserve_sn"), "aad": r["aad_name"],
        "reserve_due": _d(r.get("reserve_due")), "reserve_days": r["reserve_days"], "state": r["state"],
        "aad_battery_due": _d(r.get("aad_battery_change_due")), "aad_days": r.get("aad_days"),
    }


def _record(x: dict) -> dict:
    return {"id": x["id"], "rig": x.get("rig_label"), "kind": x["kind"], "date": _d(x.get("pack_date")),
            "service": x.get("service_performed") or x["kind"], "by": x.get("by_name") or "", "due": _d(x.get("due_date"))}


def _order(w: dict) -> dict:
    return {"id": w["id"], "no": w["no"], "rig": w.get("rig_label"), "services": w["service_labels"], "status": w["st"][0],
            "tone": w["st"][1], "created": w["created_at"].isoformat() if w.get("created_at") else None, "due": _d(w.get("due_date")),
            "stage": w.get("stage"), "stage_name": w.get("stage_name"), "stages": STAGES,
            "checks_done": (w.get("checks") or (None, None))[0], "checks_total": (w.get("checks") or (None, None))[1],
            "update": w.get("update"), "update_at": w["update_at"].isoformat() if w.get("update_at") else None,
            "show_now": bool(w.get("show_now"))}


def _invoice(i: dict) -> dict:
    return {"id": i["id"], "number": i["invoice_number"], "date": _d(i.get("issued_on")), "due": _d(i.get("due_date")),
            "total_cents": i["amount_cents"], "paid_cents": i["paid_cents"], "balance_cents": i["balance_cents"],
            "status": i["st"][0], "tone": i["st"][1], "description": i.get("description"),
            "pay_url": i.get("pay_url")}  # card payment page on heres-hopin-it-opens.com; None when it can't be paid online


def _request(q: dict) -> dict:
    return {"id": q["id"], "services": q["label"], "status": q.get("status"), "preferred": _d(q.get("preferred_date")),
            "created": q["created_at"].isoformat() if q.get("created_at") else None, "message": q.get("message")}


@router.get("/info")
def info():
    """Public: contact details and the price list for the request form."""
    return {"phone": site.PHONE, "email": site.EMAIL, "address": list(site.ADDRESS), "shop_url": site.SHOP_URL,
            "rates": [{"key": k, "name": n, "cents": c} for k, n, c in sv.RATES], "subjects": hs.SUBJECTS}


class RegisterIn(BaseModel):
    first: str = Field(min_length=1, max_length=80)
    last: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254)
    phone: str = Field(default="", max_length=40)
    password: str = Field(min_length=12, max_length=128)


@router.post("/register")
def register(body: RegisterIn, request: Request, db: DB, background: BackgroundTasks):
    site._limit(request, "register", 5)
    if spamguard.content_reasons({"first": body.first, "last": body.last})[0] >= spamguard.THRESHOLD:
        raise HTTPException(422, "Please enter your real first and last name.")
    if "@" not in body.email or "." not in body.email.split("@")[-1]:
        raise HTTPException(422, "Please enter a valid email address.")
    try:
        user = hs.register(db, first=body.first, last=body.last, email=body.email, phone=body.phone, password=body.password)
    except ValueError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    cust = hs.customer_for(db, user.id)
    if cust and cust.get("portal_status") == "pending":
        site._notify(f"Website account to confirm: {user.full_name}", [("Name", user.full_name or ""), ("Email", user.email),
                     ("Phone", body.phone), ("Matches loft customer", cust.get("name") or ""), ("Signed up in", "the HHIO phone app"),
                     ("What to do", "Open the Website Inbox and click \"It's them\" or \"Not them\".")], None, background)
    return {"access_token": create_access_token(user.id, {"role": user.role, "cv": user.credential_version}), "token_type": "bearer"}


@router.get("/me")
def me(user: Me, db: DB):
    m = hs.my_loft(db, user)
    c = m["customer"]
    return {
        "name": user.full_name, "email": user.email, "role": user.role,
        "status": (c or {}).get("portal_status") or "none", "linked": m["linked"],
        "customer": {"name": c["name"], "phone": c.get("phone"), "email": c.get("email")} if c and m["linked"] else None,
        "rigs": [_rig(r) for r in m["rigs"]],
        "next_due": _rig(m["next_due"]) if m.get("next_due") else None,
        "history": [_record(x) for x in m["history"]],
        "orders": [_order(w) for w in m["orders"]],
        "invoices": [_invoice(i) for i in m.get("invoices", [])],
        "requests": [_request(q) for q in m["requests"]],
        # Hoodoo is a division of HHIO with the same customer list. One invoice: GET /api/store/account/invoices/{number}
        "hoodoo_orders": [{"number": o["number"], "date": o["created"].isoformat() if o["created"] else None, "items": o["what"], "status": o["status"],
                           "payment": o["payment"]} for o in m["hoodoo"]["orders"]],
        "hoodoo_invoices": [{"number": i["number"], "date": _d(i["issued"]), "due": _d(i["due"]), "total": f"{i['total']:.2f}",
                             "balance": f"{i['balance']:.2f}", "status": i["state"]} for i in m["hoodoo"]["invoices"]],
        "store_orders": [{"number": o["number"], "date": o["created"].isoformat() if o["created"] else None, "items": o["what"], "status": o["status"],
                          "payment": o["payment"], "total": f"{o['total']:.2f}"} for o in m["store_orders"]],
    }


class RequestIn(BaseModel):
    services: list[str] = []
    rig_id: int | None = None
    gear: str = Field(default="", max_length=2000)
    preferred: date | None = None
    message: str = Field(default="", max_length=4000)
    phone: str = Field(default="", max_length=40)


@router.post("/requests")
def create_request(body: RequestIn, request: Request, user: Me, db: DB, background: BackgroundTasks):
    site._limit(request, "request", 6)
    try:
        rid = hs.create_request(db, user=user, name=user.full_name or user.email, email=user.email, phone=body.phone,
                                rig_id=body.rig_id, gear=body.gear, services=body.services, preferred=body.preferred,
                                message=body.message)
    except ValueError as e:
        raise HTTPException(422, str(e))
    site._notify(f"New gear request #{rid} from {user.full_name or user.email}", [("From", user.full_name or ""), ("Email", user.email),
                 ("Phone", body.phone), ("Services", ", ".join(hs.RATE_NAMES.get(s, s) for s in body.services) or "see message"),
                 ("Gear", body.gear), ("Preferred date", _d(body.preferred) or ""), ("Message", body.message),
                 ("Sent from", "the HHIO phone app")], user.email, background)
    return {"id": rid}


class MessageIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=320)
    phone: str = Field(default="", max_length=40)
    subject: str = ""
    message: str = Field(min_length=1, max_length=4000)


@router.post("/messages")
def message(body: MessageIn, request: Request, db: DB, background: BackgroundTasks):
    """Public, like the website contact form."""
    site._limit(request, "contact", 5)
    spam = spamguard.check({"name": body.name, "email": body.email, "phone": body.phone, "message": body.message},
                           own_domains=site.OWN_DOMAINS)
    try:
        mid = hs.create_message(db, name=body.name, email=body.email, phone=body.phone, subject=body.subject, message=body.message,
                                spam_reason=spam)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if spam:
        return {"id": mid}
    site._notify(f"Website message: {body.subject or 'Something else'}", [("From", body.name), ("Email", body.email),
                 ("Phone", body.phone), ("Message", body.message), ("Sent from", "the HHIO phone app")], body.email, background)
    return {"id": mid}


class DeleteIn(BaseModel):
    confirm: bool = False


@router.post("/account/delete")
def delete_account(body: DeleteIn, user: Me, db: DB, background: BackgroundTasks):
    """App Store rule: an app that makes accounts must let people delete them. The login is turned off and its name and
    email are removed; the loft keeps its rig and service records (FAA record-keeping) under the loft customer."""
    if not body.confirm:
        raise HTTPException(422, "Confirm to delete the account.")
    if user.role != "customer":
        raise HTTPException(403, "Staff accounts can't be deleted from the app.")
    import uuid

    from sqlalchemy import text

    old_name, old_email = user.full_name or "", user.email
    from app import forgeid
    try:
        forgeid.user_deleted(user)  # removes the shared sign-in on every site
    except (forgeid.Unavailable, forgeid.Conflict):
        raise HTTPException(503, "Account deletion is down for a moment. Please try again shortly.")
    db.execute(text("UPDATE loft.customers SET portal_user_id = NULL, portal_status = NULL, updated_at = now() WHERE portal_user_id = :u"),
               {"u": str(user.id)})
    user.is_active = False
    user.credential_version = int(user.credential_version or 0) + 1
    user.email = f"deleted-{uuid.uuid4().hex[:12]}@deleted.invalid"
    user.username = None
    user.full_name = "Deleted account"
    db.commit()
    site._notify(f"Website account deleted: {old_name}", [("Name", old_name), ("Email", old_email),
                 ("Deleted in", "the HHIO phone app")], None, background)
    return {"deleted": True}


@router.get("/invoices/{iid}")
def invoice_detail(iid: int, user: Me, db: DB):
    inv = hs.my_invoice(db, user, iid)
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {**_invoice(inv), "subtotal_cents": inv["subtotal_cents"], "tax_cents": inv["tax_cents"], "tax_label": inv.get("tax_label"),
            "terms": inv.get("terms"), "notes": inv.get("notes"),
            "groups": [{"work_order": g["no"], "rig": g.get("rig_label"),
                        "lines": [{"description": l["description"], "qty": l["qty_s"], "unit_cents": l["unit_cents"], "amount_cents": l["amount_cents"]}
                                  for l in g["lines"]]} for g in inv["groups"]],
            "payments": [{"date": _d(p["received_on"]), "amount_cents": p["amount_cents"], "method": p["method"]}
                         for p in inv["payments"] if not p["voided_at"]]}


@router.get("/invoices/{iid}/pdf")
def invoice_pdf(iid: int, user: Me, db: DB):
    from fastapi.responses import Response
    from app.loft import billing as bl
    inv = hs.my_invoice(db, user, iid)
    data = bl.pdf_bytes(inv) if inv else None
    if not data:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{inv["invoice_number"]}.pdf"'})

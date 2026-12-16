"""Parachute intake form: heres-hopin-it-opens.com/intake (manifest's QR code points here).

A jumper fills in their rig info, snaps a photo of the rig and of the data card, and gives an email and phone.
On submit (unless it looks like spam):
  - the loft customer is found (by their website login, then by email) or created;
  - a website login is made for a new email (role "customer", random password nobody knows) and a
    set-password link goes out by email, so only the owner of that inbox can ever sign in;
  - the rig is added to that customer (or the existing rig is reused when the container serial matches);
  - a work order is opened in the loft queue with the picked services as its line items;
  - the loft gets an email about the new work order.
Spam is kept in loft.intakes with spam_reason and creates nothing until staff click "Not spam".
"""
from __future__ import annotations

import io
import json
import logging
import os
import secrets
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import forgeid
from app.hhio import service as hs
from app.loft import service as sv
from app.models import PasswordResetToken, User
from app.security import hash_password, hash_reset_token
from app.storefront_models import CustomerProfile

logger = logging.getLogger("hoodoo.hhio.intake")

PHOTO_DIR = Path(os.getenv("LOFT_INTAKE_DIR", "/app/data/loft-intake"))
MAX_PHOTO_BYTES = 25 * 1024 * 1024
WELCOME_HOURS = 24 * 7   # set-password link in the intake email
RESET_HOURS = 24         # "Forgot password" link
BY = "Intake form"

# Rig fields on the intake form (a subset of the loft rig record), grouped for the page.
GROUPS = [
    ("Container / Harness", [("harness_mfr", "Make", "e.g. United Parachute Technologies"), ("harness_model", "Model", "e.g. Vector 3"),
                             ("harness_sn", "Serial #", ""), ("harness_dom", "Date of manufacture", "date")]),
    ("Main Canopy", [("main_mfr", "Make", "e.g. Performance Designs"), ("main_model", "Model", "e.g. Sabre3"),
                     ("main_size_sqft", "Size (sq ft)", "number")]),
    ("Reserve Canopy", [("reserve_mfr", "Make", ""), ("reserve_model", "Model", "e.g. Optimum"), ("reserve_size_sqft", "Size (sq ft)", "number"),
                        ("reserve_sn", "Serial #", ""), ("reserve_canopy_dom", "Date of manufacture", "date")]),
    ("AAD", [("aad_mfr", "Make", "e.g. Airtec (Cypres), Vigil, Mars (M2)"), ("aad_model", "Model", ""), ("aad_sn", "Serial #", ""),
             ("aad_dom", "Date of manufacture", "date")]),
]
FIELDS = [f for _, fs in GROUPS for f, _, _ in fs]
LABELS = {f: f"{g} {l}".replace("Container / Harness", "Container") for g, fs in GROUPS for f, l, _ in fs}

STAGES = ["Received", "Scheduled", "In the works", "Ready for pickup"]


def _one(db: Session, sql: str, p: dict | None = None) -> dict | None:
    r = db.execute(text(sql), p or {}).mappings().first()
    return dict(r) if r else None


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('loft.intakes')")).scalar())


# ------------------------------------------------------------------ photos
def _save_photo(iid: int, kind: str, data: bytes, filename: str) -> str | None:
    """Store one photo as a cleaned-up JPEG (turned upright, location data stripped, at most 2400 px)."""
    if not data:
        return None
    if len(data) > MAX_PHOTO_BYTES:
        raise ValueError("A photo is too large. Please use a photo under 25 MB.")
    folder = PHOTO_DIR / str(iid)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image, ImageOps
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((2400, 2400))
        out = folder / f"{kind}.jpg"
        img.save(out, "JPEG", quality=86, optimize=False)
        return f"{iid}/{kind}.jpg"
    except Exception:  # noqa: BLE001 - e.g. an iPhone HEIC the server can't read: keep the original so staff still have it
        ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
        if ext not in ("heic", "heif", "jpg", "jpeg", "png", "webp"):
            raise ValueError("That photo couldn't be read. Please take it again or use a JPG.")
        out = folder / f"{kind}.{ext}"
        out.write_bytes(data)
        return f"{iid}/{kind}.{ext}"


def photo_path(rel: str | None) -> Path | None:
    if not rel:
        return None
    p = (PHOTO_DIR / rel).resolve()
    if PHOTO_DIR.resolve() not in p.parents or not p.is_file():
        return None
    return p


# ------------------------------------------------------------------ submit
def submit(db: Session, *, name: str, email: str, phone: str, services: list[str], message: str, rig: dict,
           photos: dict[str, tuple[bytes, str]], source: str, ip: str | None, spam_reason: str | None) -> int:
    """Save the intake as sent. Returns its id. Raises ValueError for something the person must fix."""
    name, email, phone = " ".join(name.split())[:160], email.strip().lower()[:320], phone.strip()[:40]
    if not name:
        raise ValueError("Please enter your name.")
    if "@" not in email or "." not in email.split("@")[-1] or len(email) > 254 or any(c in email for c in " ,<>;:\""):
        raise ValueError("Please enter a valid email address.")
    if sum(ch.isdigit() for ch in phone) < 7:
        raise ValueError("Please enter a phone number we can reach you at.")
    services = [s for s in services if s in hs.RATE_NAMES]
    info = {}
    for f in FIELDS:
        v = (rig.get(f) or "").strip()[:80]
        if not v:
            continue
        if f in sv._DATE_FIELDS and len(v) == 7 and v[4] == "-":  # the form asks for month + year only
            v += "-01"
        try:
            sv._clean(f, v)
        except ValueError:
            raise ValueError(f"{LABELS[f]}: please check that entry.")
        info[f] = v
    if not info and not any(d for d, _ in photos.values()):
        raise ValueError("Tell us about your rig: fill in the container make or add a photo of the rig or its data card.")
    iid = db.execute(text("""INSERT INTO loft.intakes (name, email, phone, services, message, rig_info, source, spam_reason, ip)
                             VALUES (:n, :e, :p, :s, :m, CAST(:r AS jsonb), :src, :sp, :ip) RETURNING id"""),
                     {"n": name, "e": email, "p": phone or None, "s": ",".join(services) or None, "m": message.strip()[:4000] or None,
                      "r": json.dumps(info), "src": (source or "web")[:40], "sp": spam_reason, "ip": (ip or "")[:64] or None}).scalar()
    db.flush()
    try:
        paths = {k: _save_photo(iid, k, d, fn) for k, (d, fn) in photos.items()}
    except ValueError:
        db.rollback()
        raise
    db.execute(text("UPDATE loft.intakes SET rig_photo = :a, card_photo = :b WHERE id = :id"),
               {"a": paths.get("rig"), "b": paths.get("card"), "id": iid})
    db.commit()
    return iid


def _new_token(db: Session, user: User, hours: int) -> str:
    db.execute(text("DELETE FROM password_reset_tokens WHERE user_id = :u AND used_at IS NULL"), {"u": str(user.id)})
    raw = secrets.token_urlsafe(32)
    db.add(PasswordResetToken(user_id=user.id, token_sha256=hash_reset_token(raw), expires_at=datetime.now(UTC) + timedelta(hours=hours)))
    return raw


def process(db: Session, iid: int) -> dict:
    """Turn a saved intake into customer + login + rig + work order. Safe to call once per intake."""
    q = _one(db, "SELECT * FROM loft.intakes WHERE id = :id", {"id": iid})
    if not q:
        raise ValueError("Intake not found")
    if q["work_order_id"]:
        raise ValueError("That intake already has a work order")
    email, name, phone = q["email"], q["name"], q["phone"] or ""
    info = q["rig_info"] or {}

    # 1. customer: the one tied to their website login, else one with this email, else a new one
    user = db.scalar(select(User).where(User.email == email))
    cust, cust_new = (hs.customer_for(db, user.id) if user else None), False
    if not cust:
        cust = _one(db, """SELECT * FROM loft.customers WHERE lower(email) = :e
                           ORDER BY (portal_user_id IS NULL) DESC, is_active DESC, id LIMIT 1""", {"e": email})
    if not cust:
        cid = db.execute(text("""INSERT INTO loft.customers (name, email, phone, notes) VALUES (:n, :e, :p, 'From the intake form')
                                 RETURNING id"""), {"n": name, "e": email, "p": phone or None}).scalar()
        cust, cust_new = _one(db, "SELECT * FROM loft.customers WHERE id = :id", {"id": cid}), True
    cid = cust["id"]
    db.execute(text("""UPDATE loft.customers SET is_active = true, phone = COALESCE(NULLIF(phone, ''), :p), updated_at = now()
                       WHERE id = :id"""), {"p": phone or None, "id": cid})

    # 2. website login (new emails only; the password is set from the emailed link)
    new_account, token = False, None
    if not user:
        shared = False
        try:
            shared = forgeid.email_in_use(email)
        except Exception:  # noqa: BLE001 - sign-in service down: make the local login, it links up later
            logger.warning("intake #%s: shared sign-in lookup failed", iid)
        user = User(email=email, hashed_password=hash_password(secrets.token_urlsafe(32)), full_name=name, role="customer")
        db.add(user)
        db.flush()
        db.add(CustomerProfile(user_id=user.id, phone=phone or None, address={}, measurements={}))
        (forgeid.user_created_or_linked if shared else forgeid.user_created)(user)
        new_account = not shared
    pending = False
    if not cust["portal_user_id"] and not hs.customer_for(db, user.id):
        # A brand-new login can only be opened from the inbox, so link at once. An older login that only
        # matches by email waits for staff to confirm it in the Website Inbox (same rule as sign-up).
        status = "linked" if (new_account or cust_new) else "pending"
        pending = status == "pending"
        db.execute(text("UPDATE loft.customers SET portal_user_id = :u, portal_status = :s, updated_at = now() WHERE id = :id"),
                   {"u": str(user.id), "s": status, "id": cid})
    if new_account:
        token = _new_token(db, user, WELCOME_HOURS)
    db.commit()

    # 3. rig: reuse theirs when the container serial matches, else add it
    rig_id = None
    if info.get("harness_sn"):
        r = _one(db, """SELECT id FROM loft.rigs WHERE owner_id = :o AND is_active AND lower(harness_sn) = lower(:sn)
                        ORDER BY id LIMIT 1""", {"o": cid, "sn": info["harness_sn"]})
        rig_id = r["id"] if r else None
    if not rig_id:
        last = name.split()[-1] if name.split() else name
        what = info.get("harness_model") or info.get("harness_mfr") or ""
        form = {f: info.get(f) for f in sv.RIG_FIELDS}
        form["rig_label"] = f"{last} · {what}"[:80] if what else f"{name}'s rig"[:80]
        form["notes"] = f"Added from intake #{iid}"
        rig_id = sv.save_rig(db, None, form, cid, False)

    # 4. work order in the queue, with the picked services as line items
    keys = [s for s in (q["services"] or "").split(",") if s]
    kinds = list(dict.fromkeys(hs.RATE_TO_SERVICE.get(k, "other") for k in keys)) or ["other"]
    notes = [f"Intake #{iid} ({'manifest QR' if q['source'] == 'manifest' else 'website'} form)"]
    if q["message"]:
        notes.append("Customer note: " + q["message"])
    wid = sv.create_work_order(db, customer_id=cid, rig_id=rig_id, services=kinds, priority="med", due=None, rigger_id=None,
                               notes="\n".join(notes), price_cents=None, user_name=BY)
    from app.loft import billing as bl
    lines = bl.lines_from_rates(keys, db) if keys else []
    if lines:
        bl.set_lines_on_new(db, wid, lines, BY)
    else:
        bl.log(db, wid, BY, "created", f"Intake #{iid}")
    db.execute(text("""UPDATE loft.intakes SET customer_id = :c, rig_id = :r, work_order_id = :w, portal_user_id = :u,
                       new_account = :na, spam_reason = NULL WHERE id = :id"""),
               {"c": cid, "r": rig_id, "w": wid, "u": str(user.id), "na": new_account, "id": iid})
    db.commit()
    return {"intake_id": iid, "wid": wid, "wo": sv.wo_no(wid), "customer_id": cid, "rig_id": rig_id, "email": email, "name": name,
            "phone": phone, "new_account": new_account, "token": token, "pending": pending, "services": keys, "info": info,
            "message": q["message"] or "", "source": q["source"], "customer_new": cust_new}


def for_work_order(db: Session, wid: int) -> dict | None:
    if not available(db):
        return None
    q = _one(db, "SELECT * FROM loft.intakes WHERE work_order_id = :w ORDER BY id DESC LIMIT 1", {"w": wid})
    if q:
        info = q["rig_info"] or {}
        q["rows"] = [(LABELS[f], info[f]) for f in FIELDS if info.get(f)]
        q["service_names"] = [hs.RATE_NAMES.get(s, s) for s in (q["services"] or "").split(",") if s]
    return q


def spam_list(db: Session) -> list[dict]:
    if not available(db):
        return []
    return [dict(r) for r in db.execute(text("""SELECT 'intake' AS kind, id, name, email, phone, 'Rig intake' AS subject, message,
                                                 rig_info::text AS gear, spam_reason, created_at FROM loft.intakes
                                                 WHERE spam_reason IS NOT NULL AND work_order_id IS NULL
                                                 ORDER BY created_at DESC LIMIT 50""")).mappings()]


# ------------------------------------------------------------------ customer side: stages of a job
def add_stages(db: Session, orders: list[dict]) -> None:
    """Give each loft job its stage (0..3 of STAGES), checklist progress, and intake photo flags."""
    if not orders:
        return
    ids = [w["id"] for w in orders]
    insp = {r["work_order_id"]: r for r in db.execute(text(
        """SELECT DISTINCT ON (work_order_id) work_order_id, status, checklist FROM loft.inspections
           WHERE work_order_id = ANY(:ids) ORDER BY work_order_id, id DESC"""), {"ids": ids}).mappings()}
    intakes = {}
    if available(db):
        intakes = {r["work_order_id"]: dict(r) for r in db.execute(text(
            "SELECT id, work_order_id, rig_photo, card_photo FROM loft.intakes WHERE work_order_id = ANY(:ids)"), {"ids": ids}).mappings()}
    total = len(sv.CHECKLIST)
    for w in orders:
        i = insp.get(w["id"])
        done = sum(1 for k, _ in sv.CHECKLIST if (i["checklist"] or {}).get(k)) if i else 0
        st = w["status"]
        stage = {"open": 0, "scheduled": 1, "in_progress": 2, "completed": 3}.get(st)
        if stage is not None and stage < 2 and i:
            stage = 2  # the rigger has started the inspection & packing checklist
        w["stage"] = stage
        w["stage_name"] = STAGES[stage] if stage is not None else ("Cancelled" if st == "cancelled" else st)
        w["checks"] = (done, total) if i and stage == 2 else None
        w["intake"] = intakes.get(w["id"])


# ------------------------------------------------------------------ passwords on the HHIO site
def token_user(db: Session, raw: str) -> User | None:
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_sha256 == hash_reset_token(raw.strip()),
                                                     PasswordResetToken.used_at.is_(None)))
    if not row or row.expires_at < datetime.now(UTC):
        return None
    u = db.get(User, row.user_id)
    return u if u and u.is_active else None


def set_password(db: Session, raw: str, password: str) -> User:
    if len(password) < 12 or len(password) > 128:
        raise ValueError("Use a password of at least 12 characters.")
    th = hash_reset_token(raw.strip())
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_sha256 == th, PasswordResetToken.used_at.is_(None))
                    .with_for_update())
    user = db.get(User, row.user_id, with_for_update=True) if row else None
    if not row or not user or not user.is_active or row.expires_at < datetime.now(UTC):
        raise ValueError("This link has expired or was already used. Use \"Forgot password\" to get a new one.")
    user.hashed_password = hash_password(password)
    user.credential_version = (user.credential_version or 0) + 1
    row.used_at = datetime.now(UTC)
    forgeid.password_set(user)
    db.commit()
    return user


def forgot(db: Session, email: str) -> tuple[User, str] | None:
    user = db.scalar(select(User).where(User.email == email.strip().lower(), User.is_active.is_(True)))
    if not user:
        return None
    raw = _new_token(db, user, RESET_HOURS)
    db.commit()
    return user, raw


# ------------------------------------------------------------------ emails to the customer (HHIO look)
def _mail(title: str, body_html: str) -> str:
    import html as h
    return ('<div style="background:#EAF5FA;padding:24px 10px;font-family:Arial,Helvetica,sans-serif;color:#14232D">'
            '<div style="max-width:600px;margin:0 auto;background:#fff;border-radius:10px;overflow:hidden;border:1px solid #d5e8f0">'
            '<div style="background:#14232D;padding:18px 24px;color:#fff;font-weight:bold;font-size:20px;letter-spacing:.03em">'
            'HERE\'S HOPIN IT OPENS <span style="color:#49B3D8">· Parachute Loft</span></div>'
            f'<div style="padding:22px 24px;font-size:15px;line-height:1.55"><h1 style="font-size:21px;margin:0 0 12px">{h.escape(title)}</h1>{body_html}</div>'
            '<div style="padding:14px 24px;border-top:1px solid #e3eef3;font-size:12px;color:#526675">Here\'s Hopin It Opens · '
            '7362 W Parks Hwy PMB213, Wasilla, AK 99623 · 907.202.5634 · shannon@heres-hopin-it-opens.com</div></div></div>')


def _btn(url: str, label: str) -> str:
    import html as h
    return (f'<p style="margin:20px 0"><a href="{h.escape(url)}" style="background:#49B3D8;color:#fff;text-decoration:none;'
            f'padding:12px 20px;border-radius:6px;font-weight:bold;display:inline-block">{h.escape(label)}</a></p>')


def customer_email(res: dict, site: str) -> tuple[str, str, str]:
    """(subject, html, text) for the person who dropped off a rig."""
    import html as h
    wo, first = res["wo"], (res["name"].split() or ["there"])[0]
    stages = " → ".join(STAGES)
    subject = f"We've got your rig: work order {wo} · Here's Hopin It Opens"
    intro = (f"<p>Hi {h.escape(first)},</p><p>Thanks for bringing your gear to the loft. Your rig is checked in and "
             f"work order <b>{wo}</b> is in our queue.</p>")
    text_ = [f"Hi {first},", "", f"Thanks for bringing your gear to the loft. Your rig is checked in and work order {wo} is in our queue.", ""]
    if res["new_account"] and res["token"]:
        link = f"{site}/set-password?token={res['token']}"
        hours = WELCOME_HOURS // 24
        body = intro + (
            "<p><b>Your loft account is ready.</b> To finish it, choose a password:</p>" + _btn(link, "Set my password") +
            f"<p style=\"font-size:13px;color:#526675\">This link works once and expires in {hours} days. If it runs out, go to "
            f"<a href=\"{site}/forgot\">{site.replace('https://', '')}/forgot</a> and enter {h.escape(res['email'])}.</p>"
            "<p><b>How to use your account</b></p><ol style=\"padding-left:20px\">"
            "<li>Click <b>Set my password</b> above and pick a password (12 characters or more).</li>"
            f"<li>You'll land on <b>My Loft</b>. Next time, log in at <a href=\"{site}/login\">{site.replace('https://', '')}/login</a> "
            f"with {h.escape(res['email'])} and your password.</li>"
            f"<li>Under <b>Loft Jobs</b> you can follow {wo} through each stage: {h.escape(stages)}.</li>"
            "<li>Your rig, reserve repack due dates, service history and invoices are all there too.</li></ol>")
        text_ += ["Your loft account is ready. To finish it, choose a password here (works once, expires in "
                  f"{hours} days):", link, "", f"If the link runs out, go to {site}/forgot and enter {res['email']}.", "",
                  "How to use your account:", "1. Open the link above and pick a password (12 characters or more).",
                  f"2. You'll land on My Loft. Next time, log in at {site}/login with {res['email']}.",
                  f"3. Under Loft Jobs you can follow {wo} through each stage: {stages}.",
                  "4. Your rig, reserve repack due dates, service history and invoices are there too."]
    else:
        body = intro + (
            f"<p>Log in to your loft account to follow {wo} through each stage ({h.escape(stages)}).</p>" + _btn(f"{site}/login", "Open My Loft") +
            f"<p style=\"font-size:13px;color:#526675\">Use {h.escape(res['email'])}. Don't know your password? "
            f"<a href=\"{site}/forgot\">Get a new one here</a>.</p>")
        if res.get("pending"):
            body += "<p style=\"font-size:13px;color:#526675\">We'll connect your existing loft records to your login shortly.</p>"
        text_ += [f"Log in to follow {wo} through each stage ({stages}): {site}/login", f"Use {res['email']}. "
                  f"Don't know your password? Get a new one at {site}/forgot"]
    body += "<p>Questions? Just reply to this email or call 907.202.5634.</p><p>Blue skies,<br>Here's Hopin It Opens</p>"
    text_ += ["", "Questions? Reply to this email or call 907.202.5634.", "", "Blue skies,", "Here's Hopin It Opens"]
    return subject, _mail(f"Rig checked in: {wo}", body), "\n".join(text_)


def forgot_email(user: User, raw: str, site: str) -> tuple[str, str, str]:
    link = f"{site}/set-password?token={raw}"
    body = ("<p>Use the button below to choose a new password for your Here's Hopin It Opens loft account. "
            f"The link works once and expires in {RESET_HOURS} hours.</p>" + _btn(link, "Choose a new password") +
            "<p style=\"font-size:13px;color:#526675\">If you didn't ask for this, you can ignore this email.</p>")
    text_ = (f"Choose a new password for your Here's Hopin It Opens loft account (works once, expires in {RESET_HOURS} hours):\n\n"
             f"{link}\n\nIf you didn't ask for this, you can ignore this email.")
    return "Reset your loft password · Here's Hopin It Opens", _mail("Choose a new password", body), text_


def staff_rows(res: dict) -> list[tuple[str, str]]:
    info = res["info"]
    rows = [("Work order", res["wo"]), ("Name", res["name"]), ("Email", res["email"]), ("Phone", res["phone"]),
            ("Services", ", ".join(hs.RATE_NAMES.get(s, s) for s in res["services"]) or "Not picked (see work order)")]
    rows += [(LABELS[f], info[f]) for f in FIELDS if info.get(f)]
    rows += [("Note", res["message"]),
             ("Customer", "New customer" if res["customer_new"] else "Existing customer"),
             ("Login", "New account, set-password email sent" if res["new_account"] else
              ("Existing login waiting for you to confirm (Website Inbox)" if res["pending"] else "Already had a login")),
             ("From", "Manifest QR code" if res["source"] == "manifest" else "Website")]
    return rows

"""Here's Hopin It Opens customer website: accounts, gear view, requests and messages (loft schema, raw SQL).

A website login is a Hoodoo user (role "customer"), so one login works at the HoodooAK shop and here.
It is tied to one loft customer through loft.customers.portal_user_id:
  - a new email gets its own new loft customer, linked at once (there's no history to protect yet);
  - an email that matches an existing loft customer is "pending" until staff confirm it in Loft > Website,
    because nobody has proven they own that inbox (the server has no outgoing email yet).
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.loft import service as sv
from app.models import User
from app import forgeid
from app.security import hash_password
from app.storefront_models import CustomerProfile

SUBJECTS = ["Schedule a service", "Reserve repack", "Inspection", "AAD question", "Line set", "Pricing question", "Something else"]

# Website price keys -> back office work order service kinds.
RATE_TO_SERVICE = {
    "res_sport": "reserve", "res_tandem": "reserve", "asm_sport": "other", "asm_tandem": "other", "insp_main": "inspection",
    "pack_sport": "pack_job", "pack_tandem": "pack_job", "untangle": "other", "aad_open": "aad", "aad_swap": "aad",
    "lines_sport": "lines", "lines_tandem": "lines", "wash": "other", "insp_hc": "inspection",
}
RATE_NAMES = {k: n for k, n, _ in sv.RATES}
RATE_CENTS = {k: c for k, _, c in sv.RATES}


def money(cents: int) -> str:
    return f"${cents // 100:,}" + (f".{cents % 100:02d}" if cents % 100 else "")


# ------------------------------------------------------------------ accounts
def customer_for(db: Session, user_id) -> dict | None:
    return sv._one(db, "SELECT * FROM loft.customers WHERE portal_user_id = :u", {"u": str(user_id)})


def register(db: Session, *, first: str, last: str, email: str, phone: str, password: str) -> User:
    name = f"{first.strip()} {last.strip()}".strip()
    email = email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) or forgeid.email_in_use(email):
        raise ValueError("An account already uses that email. Log in instead. Your HoodooAK shop login works here too.")
    user = User(email=email, hashed_password=hash_password(password), full_name=name, role="customer")
    db.add(user)
    db.flush()
    forgeid.user_created(user)
    db.add(CustomerProfile(user_id=user.id, phone=phone.strip() or None, address={}, measurements={}))
    match = sv._one(db, """SELECT id FROM loft.customers WHERE lower(email) = :e AND portal_user_id IS NULL
                           ORDER BY id LIMIT 1""", {"e": email})
    if match:
        db.execute(text("UPDATE loft.customers SET portal_user_id = :u, portal_status = 'pending', updated_at = now() WHERE id = :id"),
                   {"u": str(user.id), "id": match["id"]})
    else:
        db.execute(text("""INSERT INTO loft.customers (name, email, phone, portal_user_id, portal_status, notes)
                           VALUES (:n, :e, :p, :u, 'linked', 'Signed up on the website')"""),
                   {"n": name, "e": email, "p": phone.strip() or None, "u": str(user.id)})
    db.commit()
    return user


def my_loft(db: Session, user: User) -> dict:
    c = customer_for(db, user.id)
    out = {"customer": c, "linked": bool(c and c["portal_status"] == "linked"), "rigs": [], "history": [], "orders": [], "invoices": [],
           "requests": sv._rows(db, """SELECT * FROM loft.service_requests WHERE portal_user_id = :u ORDER BY id DESC LIMIT 20""",
                                {"u": str(user.id)})}
    for q in out["requests"]:
        q["label"] = request_label(q)
    if not out["linked"]:
        return out
    t = sv.today()
    rigs = sv.rigs(db, owner_id=c["id"])
    if c["id"] == sv.dz_customer_id(db):  # the dropzone's own login also sees its dropzone-owned rigs
        rigs += [r for r in sv.rigs(db) if r.get("is_dz_rig") and not r.get("owner_id")]
    for r in rigs:
        b = r.get("aad_battery_change_due")
        r["aad_days"] = (b - t).days if b else None
    out["rigs"] = rigs
    out["history"] = sv.records(db, owner_id=c["id"], limit=40)
    out["orders"] = [w for w in sv.work_orders(db, customer_id=c["id"])][:20]
    from app.hhio import intake as ik
    ik.add_stages(db, out["orders"])
    from app.loft import wo_extras as wx
    latest = wx.latest_for(db, [w["id"] for w in out["orders"]])
    for w in out["orders"]:
        u = latest.get(w["id"])
        w["update"] = u["body"] if u else None
        w["update_at"] = u["created_at"] if u else None
        # "In the loft now": still in the works, or done in the last 7 days (ready for pickup)
        done = w.get("completed_at")
        w["show_now"] = w.get("stage") is not None and (w["stage"] < 3 or bool(done and (sv.today() - done.date()).days <= 7))
    from app.loft import billing as bl
    out["invoices"] = bl.invoices(db, customer_id=c["id"], portal=True)[:30]
    from app.loft import paylink
    for i in out["invoices"]:
        i["pay_url"] = paylink.online_url(db, i)
    due = [r for r in rigs if r["reserve_days"] is not None]
    out["next_due"] = min(due, key=lambda r: r["reserve_days"]) if due else None
    return out


# ------------------------------------------------------------------ requests & messages
def create_request(db: Session, *, user: User | None, name: str, email: str, phone: str, rig_id: int | None, gear: str,
                   services: list[str], preferred: date | None, message: str, spam_reason: str | None = None) -> int:
    services = [s for s in services if s in RATE_NAMES]
    if not name.strip() or not email.strip():
        raise ValueError("Your name and email are needed so we can reply")
    if not services and not message.strip():
        raise ValueError("Pick a service or tell us what you need")
    cust = customer_for(db, user.id) if user else None
    linked = bool(cust and cust["portal_status"] == "linked")
    if rig_id and not (linked and sv._one(db, "SELECT id FROM loft.rigs WHERE id = :r AND owner_id = :o AND is_active", {"r": rig_id, "o": cust["id"]})):
        rig_id = None
    rid = db.execute(text("""INSERT INTO loft.service_requests
            (portal_user_id, customer_id, rig_id, name, email, phone, gear, services, preferred_date, message, spam_reason)
            VALUES (:u, :c, :r, :n, :e, :p, :g, :s, :d, :m, :sp) RETURNING id"""),
        {"u": str(user.id) if user else None, "c": cust["id"] if linked else None, "r": rig_id, "n": name.strip()[:160],
         "e": email.strip().lower()[:320], "p": phone.strip()[:40] or None, "g": gear.strip()[:2000] or None,
         "s": ",".join(services), "d": preferred, "m": message.strip()[:4000] or None, "sp": spam_reason}).scalar()
    db.commit()
    if not spam_reason:
        from app import push
        push.staff_alert("New loft service request", f"{name.strip()}: {', '.join(RATE_NAMES[s] for s in services) or message.strip()[:100]}",
                         {"type": "loft_request", "request_id": rid})
    return rid


def create_message(db: Session, *, name: str, email: str, phone: str, subject: str, message: str, spam_reason: str | None = None) -> int:
    if not name.strip() or not email.strip() or not message.strip():
        raise ValueError("Name, email and a message are needed")
    if subject not in SUBJECTS:
        subject = "Something else"
    mid = db.execute(text("""INSERT INTO loft.web_messages (name, email, phone, subject, message, spam_reason)
                             VALUES (:n, :e, :p, :s, :m, :sp) RETURNING id"""),
                     {"n": name.strip()[:160], "e": email.strip().lower()[:320], "p": phone.strip()[:40] or None,
                      "s": subject, "m": message.strip()[:4000], "sp": spam_reason}).scalar()
    db.commit()
    if not spam_reason:
        from app import push
        push.staff_alert(f"Loft message: {subject}", f"{name.strip()}: {message.strip()[:120]}", {"type": "loft_message", "message_id": mid})
    return mid


def request_label(r: dict) -> str:
    return ", ".join(RATE_NAMES.get(s, s) for s in (r.get("services") or "").split(",") if s) or "See message"


def request_total(r: dict) -> int:
    return sum(RATE_CENTS.get(s, 0) for s in (r.get("services") or "").split(",") if s)


# ------------------------------------------------------------------ back office (Loft > Website)
def inbox(db: Session) -> dict:
    reqs = sv._rows(db, """SELECT q.*, r.rig_label, c.name AS cust_name, c.portal_status FROM loft.service_requests q
                           LEFT JOIN loft.rigs r ON r.id = q.rig_id LEFT JOIN loft.customers c ON c.id = q.customer_id
                           WHERE q.spam_reason IS NULL
                           ORDER BY (q.status = 'new') DESC, q.id DESC LIMIT 100""")
    for r in reqs:
        r["label"], r["total"] = request_label(r), request_total(r)
    msgs = sv._rows(db, "SELECT * FROM loft.web_messages WHERE spam_reason IS NULL ORDER BY (read_at IS NULL) DESC, id DESC LIMIT 100")
    spam = sv._rows(db, """SELECT 'message' AS kind, id, name, email, phone, subject, message, NULL AS gear, spam_reason, created_at
                           FROM loft.web_messages WHERE spam_reason IS NOT NULL
                           UNION ALL
                           SELECT 'request', id, name, email, phone, 'Gear request', message, gear, spam_reason, created_at
                           FROM loft.service_requests WHERE spam_reason IS NOT NULL
                           ORDER BY created_at DESC LIMIT 100""")
    from app.hhio import intake as ik
    spam = sorted(spam + ik.spam_list(db), key=lambda s: s["created_at"], reverse=True)
    pending = sv._rows(db, """SELECT c.*, u.email AS login_email, u.full_name AS login_name, u.created_at AS login_created,
                                     (SELECT COUNT(*) FROM loft.rigs r WHERE r.owner_id = c.id AND r.is_active) AS n_rigs
                              FROM loft.customers c JOIN public.users u ON u.id = c.portal_user_id
                              WHERE c.portal_status = 'pending' ORDER BY u.created_at""")
    return {"requests": reqs, "messages": msgs, "pending": pending, "spam": spam,
            "n_new": sum(1 for r in reqs if r["status"] == "new"), "n_unread": sum(1 for m in msgs if not m["read_at"])}


def counts(db: Session) -> int:
    if not db.execute(text("SELECT to_regclass('loft.service_requests')")).scalar():
        return 0
    return int(db.execute(text("""SELECT (SELECT COUNT(*) FROM loft.service_requests WHERE status = 'new' AND spam_reason IS NULL)
                                       + (SELECT COUNT(*) FROM loft.web_messages WHERE read_at IS NULL AND spam_reason IS NULL)
                                       + (SELECT COUNT(*) FROM loft.customers WHERE portal_status = 'pending')""")).scalar() or 0)


def accept_request(db: Session, qid: int, user_name: str) -> int:
    q = sv._one(db, "SELECT * FROM loft.service_requests WHERE id = :id", {"id": qid})
    if not q or q["status"] != "new":
        raise ValueError("That request was already handled")
    cid = q["customer_id"]
    if not cid:
        found = sv._one(db, "SELECT id FROM loft.customers WHERE lower(email) = :e ORDER BY id LIMIT 1", {"e": q["email"]})
        cid = found["id"] if found else sv.save_customer(db, None, q["name"], q["email"], q["phone"] or "", "", "From a website request")
    keys = [s for s in (q["services"] or "").split(",") if s]
    kinds = list(dict.fromkeys(RATE_TO_SERVICE.get(k, "other") for k in keys)) or ["other"]
    lines = [f"Website request #{q['id']}"]
    if keys:
        lines.append("Rates: " + "; ".join(f"{RATE_NAMES[k]} {money(RATE_CENTS[k])}" for k in keys if k in RATE_NAMES))
    if q["gear"]:
        lines.append("Gear: " + q["gear"])
    if q["message"]:
        lines.append("Customer note: " + q["message"])
    wid = sv.create_work_order(db, customer_id=cid, rig_id=q["rig_id"], services=kinds, priority="med", due=q["preferred_date"],
                               rigger_id=None, notes="\n".join(lines), price_cents=request_total(q) or None, user_name=user_name)
    db.execute(text("""UPDATE loft.service_requests SET status = 'accepted', customer_id = :c, work_order_id = :w,
                       handled_by = :u, handled_at = now() WHERE id = :id"""), {"c": cid, "w": wid, "u": user_name, "id": qid})
    db.commit()
    return wid


def decline_request(db: Session, qid: int, user_name: str) -> None:
    db.execute(text("""UPDATE loft.service_requests SET status = 'declined', handled_by = :u, handled_at = now()
                       WHERE id = :id AND status = 'new'"""), {"u": user_name, "id": qid})
    db.commit()


def set_spam(db: Session, kind: str, item_id: int, spam: bool, who: str) -> None:
    """Move a website message or gear request into the Spam folder, or back out of it. Nothing is deleted."""
    table = {"message": "loft.web_messages", "request": "loft.service_requests"}.get(kind)
    if not table:
        raise ValueError("Unknown item")
    reason = f"Marked as spam by {who}"[:300] if spam else None
    db.execute(text(f"UPDATE {table} SET spam_reason = :r WHERE id = :id"), {"r": reason, "id": item_id})
    db.commit()


def mark_read(db: Session, mid: int) -> None:
    db.execute(text("UPDATE loft.web_messages SET read_at = now() WHERE id = :id AND read_at IS NULL"), {"id": mid})
    db.commit()


def confirm_link(db: Session, cid: int, ok: bool) -> None:
    if ok:
        db.execute(text("UPDATE loft.customers SET portal_status = 'linked', updated_at = now() WHERE id = :id AND portal_status = 'pending'"),
                   {"id": cid})
    else:
        # Not this customer: give the login its own fresh customer record instead, so it can still send requests.
        c = sv._one(db, """SELECT c.portal_user_id, u.full_name, u.email FROM loft.customers c JOIN public.users u ON u.id = c.portal_user_id
                           WHERE c.id = :id AND c.portal_status = 'pending'""", {"id": cid})
        if c:
            db.execute(text("UPDATE loft.customers SET portal_user_id = NULL, portal_status = NULL, updated_at = now() WHERE id = :id"), {"id": cid})
            db.execute(text("""INSERT INTO loft.customers (name, email, portal_user_id, portal_status, notes)
                               VALUES (:n, :e, :u, 'linked', 'Website login (not matched to an existing customer)')"""),
                       {"n": c["full_name"] or c["email"], "e": c["email"], "u": str(c["portal_user_id"])})
    db.commit()


def my_invoice(db: Session, user: User, iid: int) -> dict | None:
    """One of the signed-in customer's own sent invoices (never drafts or voids, never someone else's)."""
    from app.loft import billing as bl
    c = customer_for(db, user.id)
    if not c or c["portal_status"] != "linked":
        return None
    inv = bl.invoice(db, iid)
    if not inv or inv["customer_id"] != c["id"] or inv["status"] in ("draft", "void"):
        return None
    from app.loft import paylink
    inv["pay_url"] = paylink.online_url(db, inv)
    return inv

"""GOA lease invoices to the dropzone (Alaska Skydive Center).

SkyForge sends a draft (goa_link.lease_invoice_send, see migration f2b4d6e8a0c1) with the period's charges worked out
from its flight logs. Here GOA reviews it, issues it (sets issue and due dates), records payment, or voids it.
Only an issued invoice can be paid; a voided one stays for the record. Sending the same period again from SkyForge
only works while the invoice is still a draft.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.goa.service import GoaError, audit, day, num, s, today

STATUS = {"draft": ("info", "Draft"), "issued": ("warn", "Issued"), "paid": ("ok", "Paid"), "void": ("muted", "Void")}


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('goa.lease_invoices') IS NOT NULL")).scalar())


def invoices(db: Session, status: str = "open") -> list[dict]:
    where = "true"
    if status == "open":
        where = "i.status IN ('draft', 'issued')"
    elif status in STATUS:
        where = "i.status = :st"
    rows = db.execute(text(f"""
        SELECT i.*, (i.total - i.amount_paid) AS balance FROM goa.lease_invoices i
        WHERE {where} ORDER BY i.period_start DESC, i.id DESC LIMIT 500
    """), {"st": status}).mappings().all()
    out = [dict(r) for r in rows]
    t = today()
    for r in out:
        r["overdue"] = r["status"] == "issued" and r["due_date"] is not None and r["due_date"] < t
    return out


def totals(db: Session) -> dict:
    r = db.execute(text("""
        SELECT COALESCE(SUM(total - amount_paid) FILTER (WHERE status = 'issued'), 0) AS outstanding,
               COUNT(*) FILTER (WHERE status = 'draft') AS drafts,
               COUNT(*) FILTER (WHERE status = 'issued' AND due_date < CURRENT_DATE) AS overdue,
               COALESCE(SUM(amount_paid) FILTER (WHERE date_part('year', paid_date) = date_part('year', CURRENT_DATE)), 0) AS paid_ytd
        FROM goa.lease_invoices
    """)).mappings().first()
    return dict(r)


def invoice(db: Session, iid: int) -> dict | None:
    r = db.execute(text("SELECT i.*, (i.total - i.amount_paid) AS balance FROM goa.lease_invoices i WHERE id = :i"), {"i": iid}).mappings().first()
    if not r:
        return None
    d = dict(r)
    d["lines"] = [dict(x) for x in db.execute(text("SELECT * FROM goa.lease_invoice_lines WHERE invoice_id = :i ORDER BY sort_order, id"), {"i": iid}).mappings().all()]
    d["overdue"] = d["status"] == "issued" and d["due_date"] is not None and d["due_date"] < today()
    return d


def _get(db: Session, iid: int) -> dict:
    d = invoice(db, iid)
    if not d:
        raise GoaError("Invoice not found")
    return d


def issue(db: Session, iid: int, form, user: str) -> None:
    d = _get(db, iid)
    if d["status"] != "draft":
        raise GoaError("Only a draft can be issued")
    when = day(form.get("issue_date"), "Issue date") or today()
    due = day(form.get("due_date"), "Due date") or when + timedelta(days=int(d["due_days"] or 30))
    db.execute(text("UPDATE goa.lease_invoices SET status = 'issued', issue_date = :w, due_date = :d, updated_at = now() WHERE id = :i"),
               {"w": when, "d": due, "i": iid})
    audit(db, d["aircraft_id"], "lease_invoice", iid, "lease invoice issued", f"{d['number']} to {d['customer']}, due {due}", user)


def record_payment(db: Session, iid: int, form, user: str) -> None:
    d = _get(db, iid)
    if d["status"] != "issued":
        raise GoaError("Issue the invoice before recording a payment")
    amt = num(form.get("amount"), "Amount")
    if amt is None or amt <= 0:
        raise GoaError("Enter the amount paid")
    paid = Decimal(str(d["amount_paid"])) + amt
    if paid > Decimal(str(d["total"])) + Decimal("0.005"):
        raise GoaError("That is more than the balance")
    when = day(form.get("paid_date"), "Paid date") or today()
    status = "paid" if paid >= Decimal(str(d["total"])) - Decimal("0.005") else "issued"
    note = s(form.get("note"), 200)
    db.execute(text("""UPDATE goa.lease_invoices SET amount_paid = :p, paid_date = :w, status = :st,
                       payment_note = COALESCE(:n, payment_note), updated_at = now() WHERE id = :i"""),
               {"p": paid, "w": when, "st": status, "n": note, "i": iid})
    audit(db, d["aircraft_id"], "lease_invoice", iid, "lease payment recorded", f"{d['number']}: {amt} on {when}{' - ' + note if note else ''}", user)


def void(db: Session, iid: int, user: str) -> None:
    d = _get(db, iid)
    if d["status"] == "paid" or Decimal(str(d["amount_paid"])) > 0:
        raise GoaError("A paid invoice can't be voided")
    db.execute(text("UPDATE goa.lease_invoices SET status = 'void', updated_at = now() WHERE id = :i"), {"i": iid})
    audit(db, d["aircraft_id"], "lease_invoice", iid, "lease invoice voided", d["number"], user)


def reopen(db: Session, iid: int, user: str) -> None:
    """Back to draft (so SkyForge can resend the period), only before any payment."""
    d = _get(db, iid)
    if d["status"] not in ("issued", "void") or Decimal(str(d["amount_paid"])) > 0:
        raise GoaError("Only an unpaid issued or void invoice can go back to draft")
    db.execute(text("UPDATE goa.lease_invoices SET status = 'draft', issue_date = NULL, due_date = NULL, updated_at = now() WHERE id = :i"), {"i": iid})
    audit(db, d["aircraft_id"], "lease_invoice", iid, "lease invoice back to draft", d["number"], user)

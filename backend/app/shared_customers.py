"""The one customer list shared by the parachute loft (HHIO) and Hoodoo, a division of HHIO.

loft.customers is the list. public.mfg_customers holds the Hoodoo side of each customer (type, terms, billing address)
and is joined by loft_customer_id. A database trigger (loft.shared_customer_sync) copies name, email, phone, address,
active and website login from the loft row to the Hoodoo row; this module does the other direction and the reads that
need both sides. Both sides of the back end and both public websites use it.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

NAME_MAX = 160


class SharedCustomerError(Exception):
    pass


def _rows(db: Session, sql: str, p: dict | None = None) -> list[dict]:
    return [dict(r) for r in db.execute(text(sql), p or {}).mappings().all()]


def email_owner(db: Session, email: str | None, *, not_loft_id: int | None = None) -> dict | None:
    """The customer who already has this email, so the same person isn't added twice."""
    email = (email or "").strip().lower()
    if not email:
        return None
    rows = _rows(db, """SELECT l.id, l.name, l.is_active, m.id::text AS mfg_id FROM loft.customers l
                        LEFT JOIN public.mfg_customers m ON m.loft_customer_id = l.id
                        WHERE lower(l.email) = :e AND l.id <> :n ORDER BY l.is_active DESC, l.id LIMIT 1""", {"e": email, "n": not_loft_id or 0})
    return rows[0] if rows else None


def push_to_loft(db: Session, row) -> int:
    """Copy a Forge customer's shared details onto the shared list (adding them to it when new). Does not commit."""
    from app.mfg.customer_accounts import billing_address, main_contact

    db.flush()
    contact, addr = main_contact(db, row.id), billing_address(db, row.id)
    p = {"n": row.name, "e": contact.email if contact else None, "p": contact.phone if contact else None, "a": bool(row.active), "m": str(row.id),
         "l": addr.lines if addr else None, "r": addr.region if addr else None, "z": addr.postal_code if addr else None, "c": addr.country if addr else None}
    if len(row.name) > NAME_MAX:
        raise SharedCustomerError(f"Customer names can be up to {NAME_MAX} characters")
    composed = "loft.shared_address(CAST(:l AS text), CAST(:r AS text), CAST(:z AS text), CAST(:c AS text))"
    if row.loft_customer_id is None:
        db.execute(text("SELECT set_config('app.mfg_customer', :m, true)"), p)
        db.execute(text(f"INSERT INTO loft.customers (name, email, phone, is_active, address) VALUES (:n, :e, :p, :a, {composed})"), p)
        db.execute(text("SELECT set_config('app.mfg_customer', '', true)"))
    else:
        db.execute(text(f"""UPDATE loft.customers SET name = :n, email = :e, phone = :p, is_active = :a, address = COALESCE({composed}, address),
                            updated_at = now() WHERE id = :id"""), {**p, "id": row.loft_customer_id})
    db.expire_all()
    return row.loft_customer_id


def link_login(db: Session, user, phone: str | None = None, *, note: str = "Signed up on the website") -> None:
    """Put a new website login on the shared list. An email already on the list waits for staff to confirm it in the
    Website Inbox, so nobody sees someone else's records by signing up with their email. Does not commit."""
    if user.role != "customer" or not user.email:
        return
    db.flush()
    p = {"u": str(user.id), "e": user.email.lower(), "n": ((user.full_name or "").strip() or user.email)[:NAME_MAX],
         "p": (phone or "").strip()[:40] or None, "note": note}
    if db.execute(text("SELECT 1 FROM loft.customers WHERE portal_user_id = :u"), p).first():
        return
    hit = db.execute(text("SELECT id FROM loft.customers WHERE lower(email) = :e AND portal_user_id IS NULL ORDER BY id LIMIT 1"), p).scalar()
    if hit:
        db.execute(text("UPDATE loft.customers SET portal_user_id = :u, portal_status = 'pending', updated_at = now() WHERE id = :id"), {**p, "id": hit})
    else:
        db.execute(text("""INSERT INTO loft.customers (name, email, phone, portal_user_id, portal_status, notes)
                           VALUES (:n, :e, :p, :u, 'linked', :note)"""), p)


def set_login(db: Session, loft_id: int, user_id) -> None:
    """Connect (or with None, disconnect) a customer's one website login. Does not commit."""
    if user_id is not None:
        other = db.execute(text("SELECT name FROM loft.customers WHERE portal_user_id = :u AND id <> :id"), {"u": str(user_id), "id": loft_id}).scalar()
        if other:
            raise SharedCustomerError(f"That sign-in already belongs to {other}")
    db.execute(text("UPDATE loft.customers SET portal_user_id = :u, portal_status = :s, updated_at = now() WHERE id = :id"),
               {"u": str(user_id) if user_id else None, "s": "linked" if user_id else None, "id": loft_id})


def counts(db: Session) -> dict[str, dict]:
    """Per Forge customer id: active rigs and open loft jobs, for the directory."""
    return {r["mid"]: r for r in _rows(db, """
        SELECT m.id::text AS mid, l.id AS loft_id,
               (SELECT COUNT(*) FROM loft.rigs r WHERE r.owner_id = l.id AND r.is_active) AS rigs,
               (SELECT COUNT(*) FROM loft.work_orders w WHERE w.customer_id = l.id AND w.status NOT IN ('completed', 'cancelled')) AS jobs
        FROM public.mfg_customers m JOIN loft.customers l ON l.id = m.loft_customer_id""")}


def loft_side(db: Session, loft_id: int | None) -> dict | None:
    """What the loft has for a customer, for the Forge customer page."""
    if loft_id is None:
        return None
    from app.loft import billing as bl
    from app.loft import service as sv

    c = sv.customer(db, loft_id)
    if not c:
        return None
    return {"id": loft_id, "cno": c["cno"], "notes": c["notes"], "rigs": sv.rigs(db, owner_id=loft_id),
            "jobs": sv.work_orders(db, customer_id=loft_id)[:20], "invoices": bl.invoices(db, customer_id=loft_id)[:20], "money": bl.money}


def hoodoo_side(db: Session, loft_id: int, *, customer_view: bool = False) -> dict[str, Any]:
    """Hoodoo orders and invoices for a shared customer. customer_view leaves out quotes, drafts and voided invoices."""
    from app.mfg import terms
    from app.mfg.business_models import MfgCustomer
    from app.mfg.order_status import ORDER_STATUSES, invoice_state, order_payment, paid_by_invoice
    from app.mfg.sales_models import MfgInvoice, MfgQuote, MfgSalesOrder, MfgSalesOrderLine

    row = db.scalar(select(MfgCustomer).where(MfgCustomer.loft_customer_id == loft_id))
    out: dict[str, Any] = {"id": None, "orders": [], "invoices": [], "quotes": [], "terms": "", "kind": "", "notes": None}
    if row is None:
        return out
    out.update(id=str(row.id), terms=terms.label(row.payment_terms), kind=row.kind.title(), notes=row.notes)
    for o in db.scalars(select(MfgSalesOrder).where(MfgSalesOrder.customer_id == row.id).order_by(MfgSalesOrder.created_at.desc()).limit(30)).all():
        lines = db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == o.id)).all()
        pay = order_payment(db, o)["state"]
        out["orders"].append({"number": o.number, "status": ORDER_STATUSES.get(o.status, o.status.replace("_", " ").title()), "created": o.created_at,
                              "what": ", ".join(f"{format(Decimal(ln.quantity).normalize(), 'f')} x {ln.description}" for ln in lines),
                              "payment": "Not Invoiced" if customer_view and pay == "Invoice Draft" else pay})
    q = select(MfgInvoice).where(MfgInvoice.customer_id == row.id).order_by(MfgInvoice.number.desc())
    if customer_view:
        q = q.where(MfgInvoice.status == "issued")
    invs = list(db.scalars(q.limit(30)).all())
    paid = paid_by_invoice(db, [i.id for i in invs]) if invs else {}
    for i in invs:
        got = paid.get(i.id, Decimal(0))
        out["invoices"].append({"id": i.id, "number": i.number, "issued": terms.shop_date(i.issued_at) if i.issued_at else None,
                                "due": terms.invoice_due(i) if i.issued_at else None, "total": i.total,
                                "balance": Decimal(0) if i.status == "void" or i.kind in ("credit", "refund") else i.total - got,
                                "state": invoice_state(i, got)})
    if not customer_view:
        out["quotes"] = [{"number": x.number, "status": x.status.replace("_", " ").title(), "created": x.created_at}
                         for x in db.scalars(select(MfgQuote).where(MfgQuote.customer_id == row.id).order_by(MfgQuote.created_at.desc()).limit(30)).all()]
    return out


def store_orders(db: Session, user) -> list[dict]:
    """The signed-in person's own hoodooak.com store orders."""
    from app.models import Order
    from app.store_emails import order_number

    rows = db.scalars(select(Order).where(Order.user_id == user.id).options(selectinload(Order.lines)).order_by(Order.created_at.desc()).limit(30)).unique().all()
    return [{"number": order_number(o.id), "status": o.status.replace("_", " ").title(), "created": o.created_at,
             "total": o.total if o.total is not None else o.subtotal, "payment": (o.payment_status or "unpaid").replace("_", " ").title(),
             "what": ", ".join(f"{ln.quantity} x {ln.label_snapshot or ln.product_name_snapshot}" for ln in o.lines)} for o in rows]


def my_hoodoo_invoice(db: Session, user, number: str):
    """One of the signed-in customer's own issued Hoodoo invoices, or None."""
    from app.mfg.business_models import MfgCustomer
    from app.mfg.sales_models import MfgInvoice

    loft_id = linked_id(db, user)
    if loft_id is None:
        return None
    return db.scalar(select(MfgInvoice).join(MfgCustomer, MfgCustomer.id == MfgInvoice.customer_id).where(
        MfgCustomer.loft_customer_id == loft_id, MfgInvoice.number == number, MfgInvoice.status == "issued"))


def invoice_view(db: Session, user, number: str) -> dict[str, Any] | None:
    """One of the signed-in customer's own invoices, Hoodoo or loft, for the website and phone apps. None when it isn't theirs."""
    d = lambda v: v.isoformat() if v else None  # noqa: E731
    m = lambda v: f"{Decimal(v):.2f}"  # noqa: E731
    inv = my_hoodoo_invoice(db, user, number)
    if inv is not None:
        from app.mfg import terms
        from app.mfg.order_status import invoice_state, paid_by_invoice
        from app.mfg.sales import METHOD_LABELS
        from app.mfg.sales_models import MfgInvoiceLine, MfgPayment, MfgPaymentAllocation

        paid = paid_by_invoice(db, [inv.id]).get(inv.id, Decimal(0))
        pays = db.execute(select(MfgPaymentAllocation.amount, MfgPayment).join(MfgPayment, MfgPayment.id == MfgPaymentAllocation.payment_id)
                          .where(MfgPaymentAllocation.invoice_id == inv.id, MfgPayment.voided_at.is_(None)).order_by(MfgPayment.posted_at)).all()
        credit = inv.kind in ("credit", "refund")
        return {"number": inv.number, "from": "Hoodoo", "date": d(terms.shop_date(inv.issued_at)) if inv.issued_at else None, "due": d(terms.invoice_due(inv)),
                "terms": terms.label(inv.payment_terms), "status": invoice_state(inv, paid), "total": m(inv.total), "paid": m(paid),
                "balance": m(0 if credit else max(inv.total - paid, Decimal(0))), "shipping": m(inv.shipping_amount), "tax": m(inv.tax_amount),
                "lines": [{"description": ln.description, "qty": format(Decimal(ln.quantity).normalize(), "f"), "amount": m(ln.quantity * ln.unit_price)}
                          for ln in db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id == inv.id)).all()],
                "payments": [{"date": d(terms.shop_date(p.posted_at)), "method": METHOD_LABELS.get(p.method, p.method), "amount": m(a)} for a, p in pays],
                "pay": None}
    loft_id = linked_id(db, user)
    if loft_id is None:
        return None
    from app.hhio import service as hs
    from app.loft import billing as bl

    mine = next((i for i in bl.invoices(db, customer_id=loft_id, portal=True) if i["invoice_number"] == number), None)
    full = hs.my_invoice(db, user, mine["id"]) if mine else None
    if full is None:
        return None
    c = lambda v: m(Decimal(int(v or 0)) / 100)  # noqa: E731
    methods = dict(bl.PAY_METHODS)
    return {"number": number, "from": "Parachute Loft", "date": d(full["issued_on"]), "due": d(full["due_date"]), "terms": full.get("terms"),
            "status": full["st"][0], "total": c(full["amount_cents"]), "paid": c(full["paid_cents"]), "balance": c(full["balance_cents"]), "shipping": "0.00",
            "tax": c(full["tax_cents"]),
            "lines": [{"description": ln["description"], "qty": ln["qty_s"], "amount": c(ln["amount_cents"])} for g in full["groups"] for ln in g["lines"]],
            "payments": [{"date": d(p["received_on"]), "method": methods.get(p["method"], p["method"]), "amount": c(p["amount_cents"])}
                         for p in full["payments"] if not p["voided_at"]],
            "pay": full.get("pay_url")}


def invoice_pdf_bytes(db: Session, user, number: str) -> bytes | None:
    """The PDF of one of the signed-in customer's own invoices, from either side."""
    inv = my_hoodoo_invoice(db, user, number)
    if inv is not None:
        from app.mfg.invoice_doc import invoice_pdf

        return bytes(invoice_pdf(db, inv))
    loft_id = linked_id(db, user)
    if loft_id is None:
        return None
    from app.hhio import service as hs
    from app.loft import billing as bl

    mine = next((i for i in bl.invoices(db, customer_id=loft_id, portal=True) if i["invoice_number"] == number), None)
    full = hs.my_invoice(db, user, mine["id"]) if mine else None
    return bl.pdf_bytes(full) if full else None


def linked_id(db: Session, user) -> int | None:
    """The customer this login may see: only once it is linked (an email match waits for staff)."""
    if user is None or user.role != "customer":
        return None
    return db.execute(text("SELECT id FROM loft.customers WHERE portal_user_id = :u AND portal_status = 'linked'"), {"u": str(user.id)}).scalar()

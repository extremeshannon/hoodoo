"""Package 010: financials (live data only)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.business_models import MfgCustomer
from app.mfg.order_status import invoice_state
from app.mfg.sales import METHOD_LABELS
from app.mfg.sales_models import MfgInvoice, MfgPayment, MfgQuote
from app.mfg.terms import due_text


def _base(db: Session) -> dict[str, Any]:
    counts = live.financial_counts(db)
    return {
        "FIN_STATS": live.stats(
            [
                ("file-text", "Quotes", "orange"),
                ("file-text", "Invoices", "blue"),
                ("credit-card", "Payments", "green"),
            ],
            {"Quotes": counts["quotes"], "Invoices": counts["invoices"], "Payments": counts["payments"]},
        ),
        "FIN_KPI": [],
        "FIN_MONTHS": ["—"],
        "FIN_REV": [0],
        "FIN_COST": [0],
        "FIN_PROFIT": [0],
        "FIN_COSTS": [],
        "FIN_PROD": [],
        "FIN_TX": [],
        "FIN_30": [],
        "QUOTES": [],
        "INVOICES": [],
        "PAYMENTS": [],
        "CUSTOMERS": {},
        "FIN_EMPTY": sum(counts.values()) == 0,
        "FIN_COUNTS": counts,
        **live.fin_dashboard_extras(),
    }


def fin_dashboard_page(db: Session) -> dict[str, Any]:
    from app.mfg import money

    return {"title": "Financial Dashboard", "sub": "dashboard", **_base(db), **money.dashboard(db, live.fmt_money)}


def fin_quotes_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgQuote).order_by(MfgQuote.created_at.desc()).limit(50)).all()
    quotes: list[tuple[str, str, str, str, str, str, str]] = []
    from decimal import Decimal

    from app.mfg.sales_models import MfgQuoteLine

    for q in rows:
        lines = db.scalars(select(MfgQuoteLine).where(MfgQuoteLine.quote_id == q.id, MfgQuoteLine.revision == q.revision)).all()
        amount = sum((ln.quantity * ln.unit_price for ln in lines), Decimal(0))
        quotes.append(
            (
                q.number,
                _invoice_customer(db, q.customer_id),
                lines[0].description + (f" +{len(lines) - 1} more" if len(lines) > 1 else "") if lines else live.MISSING,
                live.fmt_money(amount) if lines else live.MISSING,
                q.status.replace("_", " ").title(),
                live.fmt_date(q.expires_on) if q.expires_on else live.MISSING,
                live.fmt_date(q.created_at),
            )
        )
    first = rows[0] if rows else None
    selected = {
        "no": first.number if first else live.MISSING,
        "cust": _invoice_customer(db, first.customer_id) if first else live.MISSING,
        "status": first.status.replace("_", " ").title() if first else live.MISSING,
    }
    return {
        **_base(db),
        "title": "Quotes",
        "sub": "quotes",
        "QUOTES": quotes,
        "QUOTES_EMPTY": not quotes,
        "QUOTE_SELECTED": selected,
        "QUOTE_SUMMARY": [],
        "QUOTE_TOTAL": live.MISSING,
    }


def _invoice_customer(db: Session, customer_id) -> str:
    if customer_id is None:
        return live.MISSING
    row = db.get(MfgCustomer, customer_id)
    return row.name if row else live.MISSING


def fin_invoices_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgInvoice).order_by(MfgInvoice.issued_at.desc().nullslast()).limit(50)).all()
    inv: list[tuple[str, str, str, str, str, str, str, str]] = []
    from app.mfg.sales_models import MfgPaymentAllocation, MfgSalesOrder

    paid = dict(
        db.execute(select(MfgPaymentAllocation.invoice_id, func.sum(MfgPaymentAllocation.amount)).group_by(MfgPaymentAllocation.invoice_id)).all()
    )
    for i in rows:
        balance = i.total - Decimal(paid.get(i.id) or 0)
        st = invoice_state(i, paid.get(i.id))
        so = db.get(MfgSalesOrder, i.sales_order_id) if i.sales_order_id else None
        inv.append(
            (
                i.number,
                _invoice_customer(db, i.customer_id),
                so.number if so else live.MISSING,
                live.fmt_date(i.issued_at),
                due_text(i),
                live.fmt_money(i.total),
                live.fmt_money(balance) if i.status != "void" else live.MISSING,
                st,
            )
        )
    shell = live.fin_invoices_shell()
    shell.update(_invoice_charts(db, paid))
    return {
        **_base(db),
        "title": "Invoicing",
        "sub": "invoices",
        "INVOICES": inv,
        "INVOICES_EMPTY": not inv,
        **shell,
    }


def _invoice_charts(db: Session, paid: dict) -> dict[str, Any]:
    """Aging of issued invoices with a balance (by days since issue) and invoiced vs paid for six months."""
    from datetime import UTC, datetime

    from app.mfg.sales_models import MfgPaymentAllocation

    now = datetime.now(UTC)
    buckets = [("#22C55E", "0–30 days"), ("#F5C400", "31–60 days"), ("#FF7A00", "61–90 days"), ("#E5484D", "90+ days")]
    amounts = [Decimal(0)] * 4
    for inv in db.scalars(select(MfgInvoice).where(MfgInvoice.status == "issued")).all():
        bal = inv.total - Decimal(paid.get(inv.id) or 0)
        if bal <= 0 or inv.issued_at is None:
            continue
        days = (now - inv.issued_at).days
        amounts[0 if days <= 30 else 1 if days <= 60 else 2 if days <= 90 else 3] += bal
    outstanding = sum(amounts, Decimal(0))
    aging = []
    if outstanding > 0:
        for (color, label), amt in zip(buckets, amounts):
            pct = float(amt / outstanding * 100)
            aging.append((color, label, live.fmt_money(amt), f"{pct:.0f}%", pct))
    # Six calendar months, oldest first: issued invoice totals vs payments applied in that month.
    months = []
    y, m = now.year, now.month
    for _ in range(6):
        months.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    months.reverse()
    rows = []
    for y, m in months:
        start = datetime(y, m, 1, tzinfo=UTC)
        end = datetime(y + (m == 12), 1 if m == 12 else m + 1, 1, tzinfo=UTC)
        inv_total = db.scalar(
            select(func.coalesce(func.sum(MfgInvoice.total), 0)).where(
                MfgInvoice.status == "issued", MfgInvoice.issued_at >= start, MfgInvoice.issued_at < end
            )
        ) or 0
        paid_total = db.scalar(
            select(func.coalesce(func.sum(MfgPaymentAllocation.amount), 0))
            .join(MfgPayment, MfgPayment.id == MfgPaymentAllocation.payment_id)
            .where(MfgPayment.posted_at >= start, MfgPayment.posted_at < end)
        ) or 0
        rows.append((start.strftime("%b"), float(inv_total), float(paid_total)))
    top = max([max(a, b) for _, a, b in rows] + [1.0])
    return {
        "INV_AGING": aging,
        "INV_OUTSTANDING": live.fmt_money(outstanding),
        "INV_6M": rows,
        "INV_CHART_MAX": top,
        "INV_CHART_TICKS": ["$0", live.fmt_money(top / 2), live.fmt_money(top)],
    }


def payment_info(p: MfgPayment) -> str:
    """Check number and bank, card type and last 4, reference, note and void reason in one line."""
    ref = p.external_reference
    bits = [
        (f"Check #{ref}" if p.method == "check" else ref) if ref else "",
        p.bank_name or "",
        " ".join(x for x in (p.card_brand, f"ending {p.card_last4}" if p.card_last4 else "") if x),
        p.note or "",
        f"Void: {p.void_reason}" if p.voided_at else "",
    ]
    return " · ".join(b for b in bits if b) or live.MISSING


def fin_payments_page(db: Session) -> dict[str, Any]:
    """Payments as recorded, with what each was applied to, plus per-customer balances."""
    from app.mfg.sales_models import MfgPaymentAllocation

    rows = db.scalars(select(MfgPayment).order_by(MfgPayment.posted_at.desc()).limit(100)).all()
    pays = []
    by_method: dict[str, Decimal] = {}
    for p in rows:
        allocs = db.execute(
            select(MfgPaymentAllocation.amount, MfgInvoice.number)
            .join(MfgInvoice, MfgInvoice.id == MfgPaymentAllocation.invoice_id)
            .where(MfgPaymentAllocation.payment_id == p.id)
        ).all()
        applied = sum((a for a, _ in allocs), Decimal(0))
        status = "Void" if p.voided_at else "Applied" if applied >= p.amount else ("Partly applied" if applied else "Unapplied")
        pays.append(
            (
                live.fmt_date(p.posted_at),
                ", ".join(n for _, n in allocs) or live.MISSING,
                _cust_name(db, p.customer_id),
                payment_info(p),
                METHOD_LABELS.get(p.method, p.method),
                live.fmt_money(p.amount),
                status,
                str(p.id),
            )
        )
        if not p.voided_at:
            by_method[p.method] = by_method.get(p.method, Decimal(0)) + p.amount
    # Per customer: open invoice count and balance, and payments not yet applied.
    accts = []
    paid_by_inv = dict(
        db.execute(select(MfgPaymentAllocation.invoice_id, func.sum(MfgPaymentAllocation.amount)).group_by(MfgPaymentAllocation.invoice_id)).all()
    )
    custs: dict[Any, dict[str, Any]] = {}
    for inv in db.scalars(select(MfgInvoice).where(MfgInvoice.status == "issued")).all():
        bal = inv.total - Decimal(paid_by_inv.get(inv.id) or 0)
        if bal > 0:
            c = custs.setdefault(inv.customer_id, {"open": 0, "balance": Decimal(0), "unapplied": Decimal(0)})
            c["open"] += 1
            c["balance"] += bal
    applied_by_pay = dict(
        db.execute(select(MfgPaymentAllocation.payment_id, func.sum(MfgPaymentAllocation.amount)).group_by(MfgPaymentAllocation.payment_id)).all()
    )
    for p in db.scalars(select(MfgPayment).where(MfgPayment.voided_at.is_(None))).all():
        left = p.amount - Decimal(applied_by_pay.get(p.id) or 0)
        if left > 0:
            c = custs.setdefault(p.customer_id, {"open": 0, "balance": Decimal(0), "unapplied": Decimal(0)})
            c["unapplied"] += left
    for cid, c in custs.items():
        accts.append((_cust_name(db, cid), str(c["open"]), live.fmt_money(c["balance"]), live.fmt_money(c["unapplied"]), live.fmt_money(c["balance"] - c["unapplied"])))
    accts.sort()
    total = sum((p.amount for p in rows if not p.voided_at), start=Decimal("0"))
    return {
        **_base(db),
        "title": "Payments",
        "sub": "payments",
        "PAYMENTS": pays,
        "PAYMENTS_EMPTY": not pays,
        "PAY_ACCTS": accts,
        "PAY_BY_METHOD": [(METHOD_LABELS.get(m, m), live.fmt_money(v)) for m, v in sorted(by_method.items(), key=lambda kv: -kv[1])],
        "PAY_METHOD_TOTAL": live.fmt_money(total) if rows else live.MISSING,
    }


def _cust_name(db: Session, cid) -> str:
    cust = db.get(MfgCustomer, cid) if cid else None
    return cust.name if cust else live.MISSING


def fin_quote_page(db: Session, qid: str) -> dict[str, Any] | None:
    from decimal import Decimal

    from app.mfg.models import MfgProduct
    from app.mfg.sales_models import MfgQuoteLine

    row = db.scalar(select(MfgQuote).where(MfgQuote.number == qid))
    if row is None:
        return None
    lines = db.scalars(
        select(MfgQuoteLine).where(MfgQuoteLine.quote_id == row.id, MfgQuoteLine.revision == row.revision)
    ).all()
    total = sum((ln.quantity * ln.unit_price for ln in lines), Decimal(0))

    def code(pid) -> str:
        prod = db.get(MfgProduct, pid) if pid else None
        return prod.code if prod else ""

    q = {
        "no": row.number,
        "status": row.status.replace("_", " ").title(),
        "status_raw": row.status,
        "customer": _cust_name(db, row.customer_id),
        "customer_id": str(row.customer_id),
        "revision": row.revision,
        "created": live.fmt_date(row.created_at),
        "expires": live.fmt_date(row.expires_on),
        "notes": live.fmt_plain(row.notes),
        "lines": [
            {
                "description": ln.description,
                "kind": ln.kind.replace("_", " ").title(),
                "qty": f"{ln.quantity:g}",
                "price": live.fmt_money(ln.unit_price),
                "total": live.fmt_money(ln.quantity * ln.unit_price),
                "product_code": code(ln.product_id),
            }
            for ln in lines
        ],
        "total": live.fmt_money(total) if lines else live.MISSING,
    }
    return {"title": f"Quote {qid}", "sub": "quotes", "q": q, **_base(db)}


def _invoice_email(db: Session, customer_id) -> str:
    try:
        from app.mfg.invoice_doc import customer_contact

        return customer_contact(db, customer_id)["email"]
    except Exception:  # page still renders without it
        return ""


def fin_invoice_page(db: Session, iid: str) -> dict[str, Any] | None:
    from decimal import Decimal

    from app.mfg import terms
    from app.mfg.sales_models import MfgInvoiceLine, MfgPaymentAllocation, MfgSalesOrder

    row = db.scalar(select(MfgInvoice).where(MfgInvoice.number == iid))
    if row is None:
        return None
    lines = db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id == row.id)).all()
    allocs = db.execute(
        select(MfgPaymentAllocation, MfgPayment)
        .join(MfgPayment, MfgPayment.id == MfgPaymentAllocation.payment_id)
        .where(MfgPaymentAllocation.invoice_id == row.id)
    ).all()
    paid = sum((a.amount for a, _ in allocs), Decimal(0))
    so = db.get(MfgSalesOrder, row.sales_order_id) if row.sales_order_id else None
    v = {
        "no": row.number,
        "status": invoice_state(row, paid),
        "status_raw": row.status,
        "id": str(row.id),
        "balance_raw": f"{row.total - paid:.2f}",
        "kind": row.kind.replace("_", " ").title(),
        "customer": _cust_name(db, row.customer_id),
        "customer_id": str(row.customer_id),
        "email": _invoice_email(db, row.customer_id),
        "order": so.number if so else "",
        "issued": live.fmt_date(row.issued_at),
        "due": terms.due_text(row),
        "terms": terms.label(row.payment_terms),
        "terms_code": row.payment_terms,
        "terms_options": terms.OPTIONS,
        "subtotal": live.fmt_money(row.subtotal),
        "shipping": live.fmt_money(row.shipping_amount),
        "tax": live.fmt_money(row.tax_amount),
        "total": live.fmt_money(row.total),
        "paid": live.fmt_money(paid),
        "balance": live.fmt_money(row.total - paid),
        "notes": live.fmt_plain(row.notes),
        "lines": [
            (ln.description, f"{ln.quantity:g}", live.fmt_money(ln.unit_price), live.fmt_money(ln.quantity * ln.unit_price))
            for ln in lines
        ],
        "payments": [
            (live.fmt_date(p.posted_at), METHOD_LABELS.get(p.method, p.method), live.fmt_money(a.amount), payment_info(p), str(p.id))
            for a, p in allocs
        ],
    }
    return {"title": f"Invoice {iid}", "sub": "invoices", "v": v, **_base(db)}

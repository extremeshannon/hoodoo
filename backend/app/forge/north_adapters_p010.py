"""Package 010: financials (live data only)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.business_models import MfgCustomer
from app.mfg.sales_models import MfgInvoice, MfgPayment, MfgQuote


def _base(db: Session) -> dict[str, Any]:
    counts = live.financial_counts(db)
    return {
        "FIN_STATS": live.stats(
            [
                ("file-text", "Quotes", "orange"),
                ("receipt", "Invoices", "blue"),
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
    return {"title": "Financial Dashboard", "sub": "dashboard", **_base(db)}


def fin_quotes_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgQuote).order_by(MfgQuote.created_at.desc()).limit(50)).all()
    quotes: list[tuple[str, str, str, str, str, str, str]] = []
    for q in rows:
        quotes.append(
            (
                q.number,
                _invoice_customer(db, q.customer_id),
                live.MISSING,
                live.MISSING,
                q.status.replace("_", " ").title(),
                live.fmt_date(q.expires_on) if q.expires_on else live.MISSING,
                live.MISSING,
            )
        )
    first = rows[0] if rows else None
    selected = {
        "no": first.number if first else live.MISSING,
        "cust": _invoice_customer(db, first.customer_id) if first else live.MISSING,
        "status": first.status.replace("_", " ").title() if first else live.MISSING,
    }
    return {
        "title": "Quotes",
        "sub": "quotes",
        "QUOTES": quotes,
        "QUOTES_EMPTY": not quotes,
        "QUOTE_SELECTED": selected,
        "QUOTE_SUMMARY": [],
        "QUOTE_TOTAL": live.MISSING,
        **_base(db),
    }


def _invoice_customer(db: Session, customer_id) -> str:
    if customer_id is None:
        return live.MISSING
    row = db.get(MfgCustomer, customer_id)
    return row.name if row else live.MISSING


def fin_invoices_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgInvoice).order_by(MfgInvoice.issued_at.desc().nullslast()).limit(50)).all()
    inv: list[tuple[str, str, str, str, str, str, str, str]] = []
    for i in rows:
        st = i.status.replace("_", " ").title() if i.status else "Open"
        inv.append(
            (
                i.number,
                _invoice_customer(db, i.customer_id),
                live.MISSING,
                live.fmt_date(i.issued_at),
                live.fmt_date(i.due_on),
                live.fmt_money(i.total),
                live.MISSING,
                st,
            )
        )
    shell = live.fin_invoices_shell()
    return {
        "title": "Invoicing",
        "sub": "invoices",
        "INVOICES": inv,
        "INVOICES_EMPTY": not inv,
        **shell,
        **_base(db),
    }


def fin_payments_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgPayment).order_by(MfgPayment.posted_at.desc()).limit(50)).all()
    pays = [{"no": str(p.id)[:8], "amount": live.fmt_money(p.amount), "when": live.fmt_dt(p.posted_at)} for p in rows]
    total = sum((p.amount for p in rows), start=Decimal("0"))
    return {
        "title": "Payments",
        "sub": "payments",
        "PAYMENTS": pays,
        "PAYMENTS_EMPTY": not pays,
        "PAY_METHODS": [],
        "PAY_METHOD_TOTAL": live.fmt_money(total) if rows else live.MISSING,
        "PAY_SUMMARY": [],
        **_base(db),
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


def fin_invoice_page(db: Session, iid: str) -> dict[str, Any] | None:
    from decimal import Decimal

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
        "status": row.status.replace("_", " ").title(),
        "kind": row.kind.replace("_", " ").title(),
        "customer": _cust_name(db, row.customer_id),
        "customer_id": str(row.customer_id),
        "order": so.number if so else "",
        "issued": live.fmt_date(row.issued_at),
        "due": live.fmt_date(row.due_on),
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
            (live.fmt_date(p.posted_at), p.method.replace("_", " ").title(), live.fmt_money(a.amount), p.external_reference or live.MISSING)
            for a, p in allocs
        ],
    }
    return {"title": f"Invoice {iid}", "sub": "invoices", "v": v, **_base(db)}

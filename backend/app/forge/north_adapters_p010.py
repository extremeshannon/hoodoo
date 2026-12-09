"""Package 010: financials (live data only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge import north_live as live
from app.mfg.sales_models import MfgInvoice, MfgPayment, MfgQuote


def _base(db: Session) -> dict[str, Any]:
    counts = live.financial_counts(db)
    return {
        "FIN_STATS": live.zero_stats(
            [
                ("file-text", "Quotes", "orange"),
                ("receipt", "Invoices", "blue"),
                ("credit-card", "Payments", "green"),
            ]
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
    }


def fin_dashboard_page(db: Session) -> dict[str, Any]:
    return {"title": "Financial Dashboard", "sub": "dashboard", **_base(db)}


def fin_quotes_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgQuote).order_by(MfgQuote.created_at.desc()).limit(50)).all()
    quotes = [
        {
            "no": q.number,
            "cust": live.MISSING,
            "total": live.MISSING,
            "status": q.status.replace("_", " ").title(),
            "valid": live.fmt_date(q.expires_on) if q.expires_on else live.MISSING,
        }
        for q in rows
    ]
    ctx = {"title": "Quotes", "sub": "quotes", "QUOTES": quotes, "QUOTES_EMPTY": not quotes, **_base(db)}
    return ctx


def fin_invoices_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgInvoice).order_by(MfgInvoice.number.desc()).limit(50)).all()
    inv = [{"no": i.number, "status": i.status.replace("_", " ").title(), "total": live.MISSING} for i in rows]
    return {"title": "Invoicing", "sub": "invoices", "INVOICES": inv, "INVOICES_EMPTY": not inv, **_base(db)}


def fin_payments_page(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(MfgPayment).order_by(MfgPayment.posted_at.desc()).limit(50)).all()
    pays = [{"no": str(p.id)[:8], "amount": live.fmt_money(p.amount), "when": live.fmt_dt(p.posted_at)} for p in rows]
    return {"title": "Payments", "sub": "payments", "PAYMENTS": pays, "PAYMENTS_EMPTY": not pays, **_base(db)}


def fin_quote_page(db: Session, qid: str) -> dict[str, Any] | None:
    row = db.scalar(select(MfgQuote).where(MfgQuote.number == qid))
    if row is None:
        return None
    return {"title": f"Quote {qid}", "sub": "quotes", "q": {"no": row.number, "lines": []}, **_base(db)}


async def api_record_payment(iid: str, body: dict) -> dict[str, Any]:
    _ = (iid, body)
    return {"ok": False, "error": "not_available"}


def fin_invoice_page(db: Session, iid: str) -> dict[str, Any] | None:
    row = db.scalar(select(MfgInvoice).where(MfgInvoice.number == iid))
    if row is None:
        return None
    return {"title": f"Invoice {iid}", "sub": "invoices", "v": {"no": row.number, "lines": []}, **_base(db)}
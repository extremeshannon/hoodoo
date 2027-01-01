"""Payment terms for customers and their invoices.

A customer has usual terms; a new invoice starts with them and staff can change them while it is a draft. The due
date is worked out from the day the invoice is issued (Alaska date), not the day the draft was made.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

SHOP_TZ = ZoneInfo("America/Anchorage")
DEFAULT = "due_on_receipt"

# code: (label, days until due; None = last day of the month)
TERMS: dict[str, tuple[str, int | None]] = {
    "due_on_receipt": ("Due on Receipt", 0),
    "net_7": ("Net 7", 7),
    "net_10": ("Net 10", 10),
    "net_15": ("Net 15", 15),
    "net_30": ("Net 30", 30),
    "net_45": ("Net 45", 45),
    "net_60": ("Net 60", 60),
    "net_90": ("Net 90", 90),
    "1_10_net_30": ("1% 10, Net 30", 30),
    "2_10_net_30": ("2% 10, Net 30", 30),
    "eom": ("End of Month (EOM)", None),
    "cod": ("Cash on Delivery (COD)", 0),
    "cia": ("Cash in Advance (CIA)", 0),
}
# Terms that aren't a date: shown in words where the due date goes.
_WORDS = {"due_on_receipt": "On Receipt", "cod": "On Delivery", "cia": "In Advance"}

OPTIONS = [(code, label) for code, (label, _) in TERMS.items()]


def label(code: str | None) -> str:
    return TERMS.get(code or DEFAULT, TERMS[DEFAULT])[0]


def shop_date(moment: datetime | None = None) -> date:
    return (moment or datetime.now(timezone.utc)).astimezone(SHOP_TZ).date()


def due_date(code: str | None, issued: date) -> date:
    days = TERMS.get(code or DEFAULT, TERMS[DEFAULT])[1]
    if days is None:
        return issued.replace(day=calendar.monthrange(issued.year, issued.month)[1])
    return issued + timedelta(days=days)


def invoice_due(invoice) -> date:
    """The saved due date, or for a draft what it would be if issued today."""
    return invoice.due_on or due_date(invoice.payment_terms, shop_date(invoice.issued_at))


def due_text(invoice) -> str:
    return _WORDS.get(invoice.payment_terms or DEFAULT) or invoice_due(invoice).strftime("%b %-d, %Y")


def due_phrase(invoice) -> str:
    """For a sentence in the invoice email."""
    code = invoice.payment_terms or DEFAULT
    words = {"due_on_receipt": "due on receipt", "cod": "due on delivery", "cia": "due in advance"}
    return words.get(code) or f"due {due_text(invoice)} ({label(code)})"

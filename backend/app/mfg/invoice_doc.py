"""Hoodoo customer invoices: a branded PDF and the "Approve & Email" send.

Used by Forge > Financials > Invoices. Payment is taken in person (over the counter: cash, check or card at the
shop) and recorded by staff with Record a Payment; there is no online payment link on these invoices yet.

Email goes out through the Bluehost mailbox the server already has (app/hhio/mail.py send_document), sent under
the name "Hoodoo", PDF attached, with a copy to that mailbox. When no mailbox password is on the server nothing
is sent and the caller is told so.
"""
from __future__ import annotations

import html
import logging
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.business_models import MfgCustomer
from app.mfg.sales_models import MfgCustomerAddress, MfgCustomerContact, MfgInvoice, MfgInvoiceLine, MfgPaymentAllocation, MfgSalesOrder

logger = logging.getLogger("hoodoo.mfg.invoice")

BRAND = {
    "name": "HOODOO",
    "tag": "Alaska Built Gear",
    "legal": "Hoodoo - a division of Here's Hopin It Opens LLC",
    "addr1": "7362 W Parks Hwy PMB 213",
    "addr2": "Wasilla, AK 99623",
    "phone": "907.202.5634",
    "web": "hoodooak.com",
}
PAY_NOTE = "Payment is taken in person at the shop (cash, check or card). Please call 907.202.5634 to arrange pickup and payment."
HAND_PAY_NOTE = "Payment is taken in person (cash, check or card). Please call 907.202.5634 to arrange payment."


def pay_note(db: Session, invoice: MfgInvoice) -> str:
    """Hand-delivered orders aren't told to come and pick up."""
    order = db.get(MfgSalesOrder, invoice.sales_order_id) if invoice.sales_order_id else None
    return HAND_PAY_NOTE if order and order.fulfillment in ("delivered", "dropped_off") else PAY_NOTE


def _latin(s) -> str:
    s = str(s or "")
    for a, b in (("—", "-"), ("–", "-"), ("·", "-"), ("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


def _money(v) -> str:
    return f"${Decimal(v or 0):,.2f}"


def _qty(v) -> str:
    return format(Decimal(v or 0).normalize(), "f")


def _date(d) -> str:
    return d.strftime("%b %-d, %Y") if d else ""


def customer_contact(db: Session, customer_id) -> dict:
    cust = db.get(MfgCustomer, customer_id)
    contact = db.scalars(
        select(MfgCustomerContact).where(MfgCustomerContact.customer_id == customer_id).order_by(MfgCustomerContact.email.is_(None))
    ).first()
    addr = db.scalars(select(MfgCustomerAddress).where(MfgCustomerAddress.customer_id == customer_id)).first()
    lines = []
    if addr:
        lines = [x for x in (addr.lines or "").splitlines() if x.strip()]
        tail = " ".join(x for x in (addr.region, addr.postal_code) if x)
        if tail and lines:
            lines[-1] = f"{lines[-1]}, {tail}"
        elif tail:
            lines.append(tail)
    return {
        "name": cust.name if cust else "",
        "contact": contact.name if contact and contact.name and cust and contact.name != cust.name else "",
        "email": (contact.email or "").strip() if contact else "",
        "phone": (contact.phone or "").strip() if contact else "",
        "address": lines,
    }


def _paid(db: Session, invoice: MfgInvoice) -> Decimal:
    return Decimal(db.scalar(select(func.coalesce(func.sum(MfgPaymentAllocation.amount), 0)).where(MfgPaymentAllocation.invoice_id == invoice.id)) or 0)


def invoice_pdf(db: Session, invoice: MfgInvoice) -> bytes:
    from app.mfg import invoice_alpine

    if invoice_alpine.available():
        return _alpine_pdf(db, invoice)
    return _plain_pdf(db, invoice)


def _status_word(db: Session, invoice: MfgInvoice) -> str:
    if invoice.status == "draft":
        return "Draft"
    if invoice.status == "void":
        return "Void"
    return "Paid" if Decimal(invoice.total or 0) - _paid(db, invoice) <= 0 else "Due"


def _alpine_pdf(db: Session, invoice: MfgInvoice) -> bytes:
    """Shannon's Alpine template (2026-12-16)."""
    from app.mfg import invoice_alpine

    lines = db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id == invoice.id)).all()
    issued = invoice.issued_at.date() if invoice.issued_at else date.today()
    return invoice_alpine.render(
        number=invoice.number, status=_status_word(db, invoice), issued=issued, due=invoice.due_on,
        customer=customer_contact(db, invoice.customer_id),
        lines=[(ln.description, Decimal(ln.quantity), Decimal(ln.unit_price)) for ln in lines],
        subtotal=invoice.subtotal, shipping=invoice.shipping_amount, tax=invoice.tax_amount, total=invoice.total,
        paid=_paid(db, invoice), notes=invoice.notes, pay_note=pay_note(db, invoice),
        brand={"legal": "A Division of Here's Hopin It Opens LLC", "addr1": BRAND["addr1"], "addr2": BRAND["addr2"],
               "phone": BRAND["phone"], "web": BRAND["web"]},
    )


def _plain_pdf(db: Session, invoice: MfgInvoice) -> bytes:
    from fpdf import FPDF

    lines = db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id == invoice.id)).all()
    c = customer_contact(db, invoice.customer_id)
    paid = _paid(db, invoice)
    balance = Decimal(invoice.total or 0) - paid
    ink, cyan, slate, dark = (20, 28, 34), (50, 176, 213), (90, 104, 116), (9, 12, 15)

    pdf = FPDF(unit="pt", format="Letter")
    pdf.set_auto_page_break(True, margin=54)
    pdf.add_page()
    pdf.set_margins(54, 54, 54)
    # header band
    pdf.set_fill_color(*dark); pdf.rect(0, 0, 612, 92, "F")
    pdf.set_fill_color(*cyan); pdf.rect(0, 92, 612, 4, "F")
    pdf.set_xy(54, 30); pdf.set_font("Helvetica", "B", 24); pdf.set_text_color(255, 255, 255); pdf.cell(118, 26, "HOODOO")
    pdf.set_text_color(*cyan); pdf.cell(60, 26, "AK")
    pdf.set_xy(54, 58); pdf.set_font("Helvetica", "", 9.5); pdf.set_text_color(190, 205, 215); pdf.cell(200, 12, BRAND["tag"].upper())
    pdf.set_xy(358, 34); pdf.set_font("Helvetica", "B", 24); pdf.set_text_color(255, 255, 255); pdf.cell(200, 26, "INVOICE", align="R")
    status = "PAID" if invoice.status == "issued" and balance <= 0 else ("VOID" if invoice.status == "void" else ("DRAFT" if invoice.status == "draft" else ""))
    if status:
        pdf.set_xy(358, 60); pdf.set_font("Helvetica", "B", 10); pdf.set_text_color(*cyan); pdf.cell(200, 12, status, align="R")

    # from / meta
    y = 114
    pdf.set_font("Helvetica", "", 9.5); pdf.set_text_color(*slate)
    for t in (BRAND["legal"], BRAND["addr1"], BRAND["addr2"], f"{BRAND['phone']}  -  {BRAND['web']}"):
        pdf.set_xy(54, y); pdf.cell(300, 13, _latin(t)); y += 13
    y2 = 116
    issued = invoice.issued_at.date() if invoice.issued_at else date.today()
    for k, v in (("Invoice #", invoice.number), ("Date", _date(issued)), ("Due", _date(invoice.due_on) if invoice.due_on else "On receipt"),
                 ("Terms", "Due on receipt")):
        pdf.set_xy(380, y2); pdf.set_font("Helvetica", "", 9.5); pdf.set_text_color(*slate); pdf.cell(70, 13, k)
        pdf.set_font("Helvetica", "B", 9.5); pdf.set_text_color(*ink); pdf.cell(108, 13, _latin(v), align="R"); y2 += 13

    # bill to
    y = max(y, y2) + 20
    pdf.set_xy(54, y); pdf.set_font("Helvetica", "B", 9); pdf.set_text_color(*slate); pdf.cell(200, 12, "BILL TO"); y += 14
    pdf.set_font("Helvetica", "B", 11.5); pdf.set_text_color(*ink); pdf.set_xy(54, y); pdf.cell(300, 15, _latin(c["name"])); y += 15
    pdf.set_font("Helvetica", "", 9.5)
    for t in [c["contact"], *c["address"], c["email"], c["phone"]]:
        if t:
            pdf.set_xy(54, y); pdf.cell(300, 12, _latin(t)); y += 12
    y += 18

    # lines
    cols = (("Description", 286, "L"), ("Qty", 50, "R"), ("Unit price", 84, "R"), ("Amount", 84, "R"))
    pdf.set_fill_color(*dark); pdf.set_text_color(255, 255, 255); pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_xy(54, y)
    for label, w, a in cols:
        pdf.cell(w, 20, f" {label} " if a == "L" else f"{label}  ", fill=True, align=a)
    y += 20
    pdf.set_text_color(*ink); pdf.set_font("Helvetica", "", 10)
    for i, ln in enumerate(lines):
        ext = (Decimal(ln.quantity) * Decimal(ln.unit_price)).quantize(Decimal("0.01"))
        if i % 2:
            pdf.set_fill_color(240, 246, 249); pdf.rect(54, y, 504, 20, "F")
        pdf.set_xy(54, y)
        for (label, w, a), val in zip(cols, (_latin(ln.description), _qty(ln.quantity), _money(ln.unit_price), _money(ext))):
            pdf.cell(w, 20, f" {val}" if a == "L" else f"{val}  ", align=a)
        y += 20
    pdf.set_draw_color(*cyan); pdf.set_line_width(1); pdf.line(54, y + 2, 558, y + 2)
    y += 12

    # totals
    rows = [("Subtotal", _money(invoice.subtotal))]
    if Decimal(invoice.shipping_amount or 0):
        rows.append(("Shipping", _money(invoice.shipping_amount)))
    rows += [("Sales tax", _money(invoice.tax_amount)), ("Total", _money(invoice.total))]
    if paid:
        rows += [("Paid", "-" + _money(paid)), ("Balance due", _money(balance))]
    for k, v in rows:
        bold = k in ("Total", "Balance due")
        pdf.set_xy(358, y); pdf.set_font("Helvetica", "B" if bold else "", 11 if bold else 10)
        pdf.set_text_color(*(ink if bold else slate)); pdf.cell(100, 16, k)
        pdf.set_text_color(*ink); pdf.cell(100, 16, v, align="R"); y += 17

    # notes + how to pay
    y += 16
    pdf.set_xy(54, y); pdf.set_font("Helvetica", "B", 9); pdf.set_text_color(*slate); pdf.cell(200, 12, "HOW TO PAY"); y += 14
    pdf.set_xy(54, y); pdf.set_font("Helvetica", "", 10); pdf.set_text_color(*ink); pdf.multi_cell(504, 14, _latin(pay_note(db, invoice))); y = pdf.get_y() + 8
    if invoice.notes:
        pdf.set_xy(54, y); pdf.set_font("Helvetica", "B", 9); pdf.set_text_color(*slate); pdf.cell(200, 12, "NOTES"); y += 14
        pdf.set_xy(54, y); pdf.set_font("Helvetica", "", 10); pdf.set_text_color(*ink); pdf.multi_cell(504, 14, _latin(invoice.notes))
    pdf.set_xy(54, 720); pdf.set_font("Helvetica", "I", 9); pdf.set_text_color(*slate)
    pdf.cell(504, 12, "Thank you for your business.  Hoodoo - Alaska Built Gear", align="C")
    return bytes(pdf.output())


def email_invoice(db: Session, invoice: MfgInvoice) -> tuple[bool, str]:
    """Email the invoice PDF to the customer's contact. Returns (sent, address or reason)."""
    from app.hhio import mail

    c = customer_contact(db, invoice.customer_id)
    to = c["email"]
    if not to:
        return False, "this customer has no email address"
    if not mail.enabled():
        return False, "the server has no mailbox set up"
    balance = Decimal(invoice.total or 0) - _paid(db, invoice)
    greet = html.escape(c["contact"] or c["name"])
    rows = "".join(
        f'<tr><td style="padding:6px 10px;border-bottom:1px solid #e3eaee">{html.escape(ln.description)}</td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #e3eaee;text-align:right">{_qty(ln.quantity)}</td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #e3eaee;text-align:right">{_money(ln.unit_price)}</td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #e3eaee;text-align:right">{_money(Decimal(ln.quantity) * Decimal(ln.unit_price))}</td></tr>'
        for ln in db.scalars(select(MfgInvoiceLine).where(MfgInvoiceLine.invoice_id == invoice.id)).all()
    )
    body = (
        '<div style="font-family:Arial,Helvetica,sans-serif;color:#141C22;max-width:620px">'
        '<div style="background:#090C0F;padding:16px 20px;border-bottom:4px solid #32B0D5">'
        '<b style="font-size:22px;letter-spacing:.04em;color:#fff">HOODOO</b>'
        '<div style="color:#bccdd7;font-size:11px;letter-spacing:.12em">ALASKA BUILT GEAR</div></div>'
        f'<div style="padding:18px 20px;font-size:15px;line-height:1.5"><p>Hi {greet},</p>'
        f'<p>Here is invoice <b>{html.escape(invoice.number)}</b> from Hoodoo. The amount due is <b>{_money(balance)}</b>, due on receipt. '
        'The PDF is attached.</p>'
        f'<table style="border-collapse:collapse;width:100%;font-size:14px;margin:10px 0"><tr style="background:#eef5f8">'
        '<th style="padding:6px 10px;text-align:left">Item</th><th style="padding:6px 10px;text-align:right">Qty</th>'
        '<th style="padding:6px 10px;text-align:right">Each</th><th style="padding:6px 10px;text-align:right">Amount</th></tr>'
        f'{rows}<tr><td colspan="3" style="padding:8px 10px;text-align:right"><b>Total</b></td>'
        f'<td style="padding:8px 10px;text-align:right"><b>{_money(invoice.total)}</b></td></tr></table>'
        f'<p><b>How to pay:</b> {html.escape(pay_note(db, invoice))}</p>'
        '<p>Thank you,<br>Shannon<br>Hoodoo</p></div>'
        '<div style="padding:12px 20px;border-top:1px solid #e3eaee;font-size:12px;color:#5a6874">'
        'Hoodoo - 7362 W Parks Hwy PMB 213, Wasilla, AK 99623 - 907.202.5634</div></div>'
    )
    text = (f"Hi {c['contact'] or c['name']},\n\nHere is invoice {invoice.number} from Hoodoo. Amount due: {_money(balance)}, "
            f"due on receipt. The PDF is attached.\n\nHow to pay: {pay_note(db, invoice)}\n\nThank you,\nShannon\nHoodoo\n907.202.5634")
    ok = mail.send_document(
        to=to, subject=f"Hoodoo invoice {invoice.number} - {_money(balance)}", html_body=body, text_body=text,
        attachment=invoice_pdf(db, invoice), filename=f"Hoodoo-{invoice.number}.pdf", from_name="Hoodoo",
    )
    if not ok:
        logger.warning("invoice %s email to %s failed", invoice.number, to)
        return False, "the mail server did not accept it"
    return True, to

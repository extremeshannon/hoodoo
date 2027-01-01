"""Hoodoo purchase order PDF (the Alpine look of the customer invoice) and the email to the vendor.

The header art is the invoice template's with the word INVOICE taken out (invoice_assets/alpine_po_bg.jpg). The email
goes only when staff press Approve & Email on the purchase order; replies come back to the shop mailbox.
"""
from __future__ import annotations

import html
import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.mfg import purchasing, terms
from app.mfg.business_models import MfgPurchaseOrder
from app.mfg.invoice_alpine import ASSETS, CYAN, NAVY, RULE, S, _Doc, _money, _p, _qty
from app.mfg.invoice_doc import BRAND
from app.mfg.models import MfgSupplier, MfgUnit

logger = logging.getLogger("hoodoo.mfg.purchase_order")

WHITE = (255, 255, 255)
ROW = 36  # template px per item
LINE = 22  # and for each further line of a long description
MORE = 32  # room for "Continued on the next page"
BOTTOM = 1085  # where the mountains start
TABLE_END = 1240  # how far a table that carries on to the next page may run


def _clean(text) -> str:
    """Only characters the Barlow files have (they are the Latin subset)."""
    s = str(text or "")
    for a, b in (("\u2033", '"'), ("\u2032", "'"), ("\u00d7", "x"), ("\u2011", "-"), ("\t", " ")):
        s = s.replace(a, b)
    return "".join(c if ord(c) < 256 or c in "–—‘’“”•…™€" else "?" for c in s)


def _fit(d: _Doc, text: str, width: float, size: float, font=("Bar", "")) -> str:
    """Shorten text to a width in template px."""
    d.pdf.set_font(font[0], font[1], size)
    text = _clean(text)
    if d.pdf.get_string_width(text) <= _p(width):
        return text
    while text and d.pdf.get_string_width(text + "…") > _p(width):
        text = text[:-1]
    return text.rstrip() + "…"


def _wrap(d: _Doc, text: str, width: float, size: float) -> list[str]:
    """All of the text, on as many lines as it takes."""
    out, line = [], ""
    for word in _clean(text).split():
        d.pdf.set_font("Bar", "", size)
        if not line or d.pdf.get_string_width(f"{line} {word}") <= _p(width):
            line = f"{line} {word}".strip()
        else:
            out.append(line)
            line = word
    return [_fit(d, t, width, size) for t in [*out, line]]


def _qty_unit(db: Session, line) -> str:
    unit = db.get(MfgUnit, line.unit_id)
    code = unit.code if unit else ""
    return f"{_qty(line.quantity)} {code}".strip()


def status_word(po: MfgPurchaseOrder) -> str:
    return {"Draft": "Draft", "Cancelled": "Cancelled"}.get(purchasing.PO_STATUS.get(po.status, ""), "Ordered")


def po_pdf(db: Session, po: MfgPurchaseOrder, *, status: str | None = None) -> bytes:
    who = db.get(MfgSupplier, po.supplier_id)
    rows = purchasing.lines(db, po)
    sums = purchasing.totals(po, rows)
    missing = purchasing.unpriced(rows)
    day = po.order_date or terms.shop_date()
    d = _Doc()
    pdf = d.pdf
    pdf.set_title(f"Hoodoo {po.number}")

    def page() -> None:
        pdf.add_page()
        pdf.image(str(ASSETS / "alpine_po_bg.jpg"), x=0, y=0, w=612, h=1426 * S)
        d.text(1066, 150, "PURCHASE ORDER", 30, ("Cond", "BI"), WHITE, align="R")
        d.poly([(880, 194), (1081, 194), (1060, 231), (859, 231)], CYAN)
        d.text(970, 213, (status or status_word(po)).upper(), 20, ("Cond", "BI"), NAVY, align="C")

    page()
    d.text(58, 285, "Hoodoo™", 15, ("Bar", "B"))
    y = 313
    for t in ("A Division of Here's Hopin It Opens LLC", BRAND["addr1"], BRAND["addr2"]):
        d.text(58, y, t, 12)
        y += 27
    d.text(58, y, BRAND["phone"], 12)
    d.rect(212, y - 10, 215, y + 11, NAVY)
    d.text(241, y, BRAND["web"], 12)

    meta = [("PO #", po.number), ("Date", day.strftime("%b %-d, %Y")), ("Terms", terms.label(po.payment_terms))]
    if po.expected_on:
        meta.append(("Needed By", po.expected_on.strftime("%b %-d, %Y")))
    if po.shipping_method:
        meta.append(("Ship Via", po.shipping_method))
    if po.supplier_reference:
        meta.append(("Your Ref", po.supplier_reference))
    if who and who.account_number:
        meta.append(("Our Account", who.account_number))
    step = 36 if len(meta) <= 4 else 27
    d.rect(707, 282, 711, 282 + step * len(meta) - 8, CYAN)
    for i, (k, v) in enumerate(meta):
        yy = 292 + i * step
        d.text(742, yy, k, 12)
        d.text(1055, yy, _fit(d, v, 190, 12, ("Bar", "B")), 12, ("Bar", "B"), align="R")
        if i < len(meta) - 1:
            d.line(742, yy + step / 2, 1055, yy + step / 2, RULE, 0.5)

    top = 482
    ends = []
    for x, label, text in (
        (35, "VENDOR", [who.name if who else "", who.contact_name, *(who.address or "").splitlines(), who.email, who.phone] if who else []),
        (560, "SHIP TO", (po.ship_to or purchasing.SHIP_TO).splitlines()),
    ):
        d.tab(x, top, x + 277, top + 35, label, slashes_left=True)
        y = top + 59
        for i, t in enumerate([t for t in text if t and t.strip()][:7]):
            d.text(x + 33, y, _fit(d, t.strip(), 460, 13.5 if i == 0 else 12), 13.5 if i == 0 else 12, ("Bar", "B" if i == 0 else ""))
            y += 27
        ends.append(y)
    top = max(ends) + 18

    def header(top: float, body: float, foot: float) -> float:
        pdf.set_draw_color(*RULE)
        pdf.set_line_width(0.8)
        pdf.set_fill_color(252, 253, 254)
        pdf.rect(_p(40), _p(top), _p(1030), _p(50 + body + foot), round_corners=True, corner_radius=_p(14), style="DF")
        pdf.set_fill_color(*NAVY)
        pdf.rect(_p(40), _p(top), _p(1030), _p(46), round_corners=("TOP_LEFT", "TOP_RIGHT"), corner_radius=_p(14), style="F")
        d.rect(40, top + 46, 1070, top + 50, CYAN)
        for x, label, align in ((66, "ITEM", "L"), (560, "VENDOR PART #", "L"), (790, "QTY", "R"), (920, "UNIT PRICE", "R"), (1046, "AMOUNT", "R")):
            d.text(x, top + 23, label, 13.5, ("Cond", "B"), WHITE, align=align)
        return top + 50

    summary = [("Subtotal", sums["subtotal"])]
    if sums["shipping"]:
        summary.append(("Shipping", sums["shipping"]))
    if sums["tax"]:
        summary.append(("Tax", sums["tax"]))
    foot = 36 * len(summary) + 88 + (26 if missing else 0)
    left = [(line, _wrap(d, line.description, 478, 11.5)) for line in rows]
    height = lambda items: sum(ROW + LINE * (len(t) - 1) for _, t in items)  # noqa: E731
    while True:
        last = height(left) <= BOTTOM - top - 50 - foot
        part = left
        if not last:
            take = 1
            while take < len(left) - 1 and height(left[: take + 1]) <= TABLE_END - top - 50 - MORE:  # keep a line to go with the totals
                take += 1
            part = left[:take]
        left = left[len(part):]
        y = header(top, max(ROW, height(part)), foot if last else MORE)
        for line, texts in part:
            yc = y + ROW / 2
            for n, t in enumerate(texts):
                d.text(66, yc + LINE * n, t, 11.5)
            d.text(560, yc, _fit(d, line.supplier_part_number or "", 150, 11.5), 11.5)
            d.text(790, yc, _qty_unit(db, line), 11.5, align="R")
            d.text(920, yc, "To confirm" if line.unit_price is None else purchasing.price_text(line.unit_price), 11.5, align="R")
            d.text(1046, yc, "" if line.unit_price is None else _money(purchasing.line_amount(line)), 11.5, align="R")
            y += ROW + LINE * (len(texts) - 1)
            d.line(52, y, 1057, y, RULE, 0.5)
        if last:
            break
        d.text(1046, y + MORE / 2, "Continued on the next page", 10.5, ("BarS", ""), NAVY, align="R")
        page()
        d.text(58, 285, f"{po.number} (continued)", 15, ("Bar", "B"))
        top = 312

    y += 26
    for k, v in summary:
        d.text(697, y, k, 12.5)
        d.text(1046, y, _money(v), 12.5, align="R")
        y += 36
    ty1, ty2 = y - 10, y + 40
    d.poly([(840, ty1), (1070, ty1), (1070, ty2), (820, ty2)], CYAN)
    d.poly([(640, ty1), (862, ty1), (832, ty2), (610, ty2)], NAVY)
    d.poly([(612, ty1), (636, ty1), (606, ty2), (590, ty2)], CYAN)
    d.text(727, (ty1 + ty2) / 2, "TOTAL", 16, ("Cond", "B"), WHITE, align="C")
    d.text(1050, (ty1 + ty2) / 2, _money(sums["total"]), 18, ("Cond", "B"), WHITE, align="R")
    if missing:
        d.text(1046, ty2 + 20, "Total is without the lines still to be priced", 10.5, align="R")

    sy = max(ty2 + 56 + (20 if missing else 0), 1010)
    d.card(40, sy + 24, 535, f"Please put {po.number} on your invoice and packing slip, and email the invoice to shannon@heres-hopin-it-opens.com.", 11.5, lh=25)
    d.tab(35, sy, 385, sy + 46, "INVOICING", icon="card")
    if po.notes:
        d.card(575, sy + 24, 1070, _clean(po.notes)[:420], 11.5, lh=25)
        d.tab(570, sy, 850, sy + 46, "NOTES", icon="clip")
    return bytes(pdf.output())


def can_email(db: Session, po: MfgPurchaseOrder) -> str | None:
    """Why this purchase order can't be emailed, or None."""
    from app.hhio import mail

    who = db.get(MfgSupplier, po.supplier_id)
    if who is None or not who.email:
        return "this vendor has no email address. Add one on the vendor's page"
    if not mail.enabled():
        return "the server has no mailbox set up"
    return None


def email_po(db: Session, po: MfgPurchaseOrder) -> tuple[bool, str]:
    """Email the PDF to the vendor. Returns (sent, address or reason)."""
    from app.hhio import mail

    reason = can_email(db, po)
    if reason:
        return False, reason
    who = db.get(MfgSupplier, po.supplier_id)
    rows = purchasing.lines(db, po)
    total = purchasing.totals(po, rows)["total"]
    missing = purchasing.unpriced(rows)
    greet = who.contact_name or who.name
    cell = "padding:6px 10px;border-bottom:1px solid #e3eaee"
    body_rows = "".join(
        f'<tr><td style="{cell}">{html.escape(r.description)}'
        + (f'<br><span style="color:#5a6874;font-size:12px">Part # {html.escape(r.supplier_part_number)}</span>' if r.supplier_part_number else "")
        + f'</td><td style="{cell};text-align:right;white-space:nowrap">{html.escape(_qty_unit(db, r))}</td>'
        f'<td style="{cell};text-align:right">{"Please confirm" if r.unit_price is None else purchasing.price_text(r.unit_price)}</td>'
        f'<td style="{cell};text-align:right">{"" if r.unit_price is None else _money(purchasing.line_amount(r))}</td></tr>'
        for r in rows
    )
    need = f" We need it by {po.expected_on.strftime('%b %-d, %Y')}." if po.expected_on else ""
    ask = " Please reply with the price for the lines marked to confirm." if missing else ""
    ship = ", ".join(x.strip() for x in (po.ship_to or purchasing.SHIP_TO).splitlines() if x.strip())
    intro = f"Please accept this purchase order from Hoodoo.{need} The PDF is attached.{ask}"
    close = f"Please reply to confirm the order and when it will ship, and put {po.number} on your invoice."
    body = (
        '<div style="font-family:Arial,Helvetica,sans-serif;color:#141C22;max-width:620px">'
        '<div style="background:#090C0F;padding:16px 20px;border-bottom:4px solid #32B0D5">'
        '<b style="font-size:22px;letter-spacing:.04em;color:#fff">HOODOO</b>'
        '<div style="color:#bccdd7;font-size:11px;letter-spacing:.12em">ALASKA BUILT GEAR</div></div>'
        f'<div style="padding:18px 20px;font-size:15px;line-height:1.5"><p>Hi {html.escape(greet)},</p>'
        f'<p>{html.escape(intro)}</p><p><b>Purchase order {html.escape(po.number)}</b></p>'
        '<table style="border-collapse:collapse;width:100%;font-size:14px;margin:10px 0"><tr style="background:#eef5f8">'
        '<th style="padding:6px 10px;text-align:left">Item</th><th style="padding:6px 10px;text-align:right">Qty</th>'
        '<th style="padding:6px 10px;text-align:right">Each</th><th style="padding:6px 10px;text-align:right">Amount</th></tr>'
        f'{body_rows}<tr><td colspan="3" style="padding:8px 10px;text-align:right"><b>Total{" (priced lines)" if missing else ""}</b></td>'
        f'<td style="padding:8px 10px;text-align:right"><b>{_money(total)}</b></td></tr></table>'
        f'<p><b>Ship to:</b> {html.escape(ship)}<br><b>Terms:</b> {html.escape(terms.label(po.payment_terms))}</p>'
        + (f'<p><b>Notes:</b> {html.escape(po.notes)}</p>'.replace("\n", "<br>") if po.notes else "")
        + f'<p>{html.escape(close)}</p><p>Thank you,<br>Shannon<br>Hoodoo</p></div>'
        '<div style="padding:12px 20px;border-top:1px solid #e3eaee;font-size:12px;color:#5a6874">'
        'Hoodoo - 7362 W Parks Hwy PMB 213, Wasilla, AK 99623 - 907.202.5634</div></div>'
    )
    listing = "\n".join(f"- {_qty_unit(db, r)}  {r.description}" + (f" (part # {r.supplier_part_number})" if r.supplier_part_number else "") for r in rows)
    text = (f"Hi {greet},\n\n{intro}\n\nPurchase order {po.number}\n{listing}\nTotal: {_money(total)}\n\nShip to: {ship}\n"
            f"Terms: {terms.label(po.payment_terms)}\n" + (f"Notes: {po.notes}\n" if po.notes else "")
            + f"\n{close}\n\nThank you,\nShannon\nHoodoo\n907.202.5634")
    ok = mail.send_document(to=who.email, subject=f"Hoodoo purchase order {po.number}", html_body=body, text_body=text,
                            attachment=po_pdf(db, po), filename=f"Hoodoo-{po.number}.pdf", from_name="Hoodoo")
    if not ok:
        logger.warning("purchase order %s email to %s failed", po.number, who.email)
        return False, "the mail server did not accept it"
    po.sent_at = datetime.now(timezone.utc)
    po.sent_to = who.email
    db.commit()
    return True, who.email

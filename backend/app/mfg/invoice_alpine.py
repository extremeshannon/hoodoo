"""Hoodoo "Alpine" invoice PDF (Shannon's template, 2026-12-16).

Artwork (header with logo and INVOICE, Alaska map, mountain footer) is one background image,
invoice_assets/alpine_bg.jpg, cut from the approved template. Everything that changes per invoice is drawn on top
with Barlow / Barlow Condensed (invoice_assets/*.ttf, SIL OFL). Coordinates are template pixels (1103 x 1426).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

ASSETS = Path(__file__).with_name("invoice_assets")
S = 612 / 1103  # template px -> PDF pt
NAVY, NAVY2 = (3, 22, 38), (6, 34, 58)
CYAN = (0, 206, 251)
INK, SLATE, RULE = (14, 22, 30), (60, 72, 84), (196, 209, 218)


def available() -> bool:
    return (ASSETS / "alpine_bg.jpg").exists()


def _p(v: float) -> float:
    return v * S


class _Doc:
    def __init__(self):
        from fpdf import FPDF

        pdf = FPDF(unit="pt", format="Letter")
        pdf.set_auto_page_break(False)
        pdf.set_margins(0, 0, 0)
        for fam, style, fn in (("Bar", "", "barlow-latin-400-normal.ttf"), ("Bar", "B", "barlow-latin-700-normal.ttf"),
                               ("BarS", "", "barlow-latin-600-normal.ttf"), ("Cond", "", "barlow-condensed-latin-600-normal.ttf"),
                               ("Cond", "B", "barlow-condensed-latin-700-normal.ttf"), ("Cond", "BI", "barlow-condensed-latin-800-italic.ttf")):
            pdf.add_font(fam, style, str(ASSETS / fn))
        self.pdf = pdf

    def text(self, x, y, s, size, font=("Bar", ""), color=INK, align="L", w=None):
        """y = vertical centre of the text, in template px."""
        pdf = self.pdf
        pdf.set_font(font[0], font[1], size)
        pdf.set_text_color(*color)
        h = size * 1.2
        if align == "L":
            pdf.set_xy(_p(x), _p(y) - h / 2)
            pdf.cell(w or 0, h, s)
        elif align == "R":
            tw = pdf.get_string_width(s)
            pdf.set_xy(_p(x) - tw, _p(y) - h / 2)
            pdf.cell(tw, h, s)
        else:
            tw = pdf.get_string_width(s)
            pdf.set_xy(_p(x) - tw / 2, _p(y) - h / 2)
            pdf.cell(tw, h, s)

    def poly(self, pts, color):
        self.pdf.set_fill_color(*color)
        self.pdf.polygon([(_p(a), _p(b)) for a, b in pts], style="F")

    def rect(self, x1, y1, x2, y2, color):
        self.pdf.set_fill_color(*color)
        self.pdf.rect(_p(x1), _p(y1), _p(x2 - x1), _p(y2 - y1), style="F")

    def line(self, x1, y1, x2, y2, color, width=1.0):
        self.pdf.set_draw_color(*color)
        self.pdf.set_line_width(width)
        self.pdf.line(_p(x1), _p(y1), _p(x2), _p(y2))

    def tab(self, x1, y1, x2, y2, label, icon=None, slashes_left=False):
        """Dark slanted tab with cyan accents (BILL TO / HOW TO PAY / NOTES)."""
        k = (y2 - y1) * 0.45
        self.poly([(x1 + k, y1), (x2, y1), (x2 - k, y2), (x1, y2)], NAVY)
        if slashes_left:
            for o in (0, 22):
                self.poly([(x1 + k + o, y1), (x1 + k + o + 14, y1), (x1 + o + 14, y2), (x1 + o, y2)], CYAN)
        else:
            self.poly([(x2 - 4, y1), (x2 + 16, y1), (x2 - k + 16, y2), (x2 - k - 4, y2)], CYAN)
        tx = x1 + (72 if slashes_left else 40)
        if icon:
            self._icon(icon, x1 + 40, (y1 + y2) / 2)
            tx = x1 + 122
        self.text(tx, (y1 + y2) / 2 + 1, label, 15 if not icon else 15.5, ("Cond", "BI" if slashes_left else "B"), (255, 255, 255))

    def _icon(self, kind, x, yc):
        pdf = self.pdf
        pdf.set_draw_color(*CYAN)
        pdf.set_line_width(1.4)
        if kind == "card":
            pdf.rect(_p(x), _p(yc - 16), _p(50), _p(32), round_corners=True, corner_radius=2.5, style="D")
            self.rect(x, yc - 8, x + 50, yc - 3, CYAN)
            self.rect(x + 7, yc + 7, x + 20, yc + 10, CYAN)
        else:
            pdf.rect(_p(x + 6), _p(yc - 18), _p(36), _p(38), round_corners=True, corner_radius=2.5, style="D")
            self.rect(x + 16, yc - 22, x + 32, yc - 15, CYAN)
            for i in range(3):
                self.rect(x + 13, yc - 6 + i * 9, x + 16, yc - 3 + i * 9, CYAN)
                self.rect(x + 20, yc - 6 + i * 9, x + 35, yc - 3 + i * 9, CYAN)

    def para(self, x, y, w, s, size, color=INK, lh=27):
        pdf = self.pdf
        pdf.set_font("Bar", "", size)
        pdf.set_text_color(*color)
        pdf.set_xy(_p(x), _p(y))
        pdf.multi_cell(_p(w), _p(lh), s, align="L")

    def card(self, x1, y1, x2, s, size, pad=30, lh=27):
        """Paragraph on a light panel, so it stays readable over the mountain artwork."""
        pdf = self.pdf
        pdf.set_font("Bar", "", size)
        n = len(pdf.multi_cell(_p(x2 - x1 - 2 * pad), _p(lh), s, align="L", dry_run=True, output="LINES"))
        pdf.set_draw_color(*RULE)
        pdf.set_line_width(0.8)
        pdf.set_fill_color(252, 253, 254)
        pdf.rect(_p(x1), _p(y1), _p(x2 - x1), _p(34 + n * lh + 14), round_corners=True, corner_radius=_p(12), style="DF")
        self.para(x1 + pad, y1 + 34, x2 - x1 - 2 * pad, s, size, lh=lh)


def _money(v) -> str:
    return f"${Decimal(v or 0):,.2f}"


def _qty(v) -> str:
    return format(Decimal(v or 0).normalize(), "f")


def render(*, number: str, status: str, issued: date, due: date | None, customer: dict, lines: list[tuple[str, Decimal, Decimal]],
           subtotal, shipping, tax, total, paid, notes: str | None, pay_note: str, brand: dict) -> bytes:
    d = _Doc()
    pdf = d.pdf
    pdf.add_page()
    pdf.image(str(ASSETS / "alpine_bg.jpg"), x=0, y=0, w=612, h=1426 * S)

    # status badge (repaints the template's DRAFT badge)
    d.poly([(880, 194), (1081, 194), (1060, 231), (859, 231)], CYAN)
    d.text(970, 213, status.upper(), 20, ("Cond", "BI"), NAVY, align="C")

    # company block
    d.text(58, 285, "Hoodoo™", 15, ("Bar", "B"))
    y = 313
    for t in (brand["legal"], brand["addr1"], brand["addr2"]):
        d.text(58, y, t, 12)
        y += 27
    d.text(58, y, brand["phone"], 12)
    d.rect(212, y - 10, 215, y + 11, NAVY)
    d.text(241, y, brand["web"], 12)

    # invoice meta
    d.rect(707, 282, 711, 413, CYAN)
    rows = (("Invoice #", number), ("Date", issued.strftime("%b %-d, %Y")),
            ("Due", due.strftime("%b %-d, %Y") if due and due != issued else "On Receipt"), ("Terms", "Due on Receipt"))
    for i, (k, v) in enumerate(rows):
        yy = 292 + i * 36
        d.text(742, yy, k, 12)
        d.text(1055, yy, v, 12, ("Bar", "B"), align="R")
        if i < 3:
            d.line(742, yy + 17, 1055, yy + 17, RULE, 0.5)

    # bill to
    d.tab(35, 447, 312, 482, "BILL TO", slashes_left=True)
    d.text(68, 506, customer["name"], 13.5, ("Bar", "B"))
    y = 534
    for t in [customer.get("contact"), *customer.get("address", []), customer.get("email"), customer.get("phone")]:
        if t:
            d.text(68, y, t, 12)
            y += 27

    # line table
    top = max(597, y + 22)
    row_h = 52 if len(lines) <= 4 else max(30, int(210 / len(lines)))
    rows_end = top + 52 + row_h * max(1, len(lines))
    box_end = rows_end + 170 + (40 if Decimal(shipping or 0) else 0) + (80 if Decimal(paid or 0) else 0)
    pdf.set_draw_color(*RULE)
    pdf.set_line_width(0.8)
    pdf.set_fill_color(252, 253, 254)
    pdf.rect(_p(40), _p(top), _p(1030), _p(box_end - top), round_corners=True, corner_radius=_p(14), style="DF")
    pdf.set_fill_color(*NAVY)
    pdf.rect(_p(40), _p(top), _p(1030), _p(50), round_corners=("TOP_LEFT", "TOP_RIGHT"), corner_radius=_p(14), style="F")
    d.rect(40, top + 50, 1070, top + 55, CYAN)
    for o in (0, 30):
        d.poly([(560 + o, top), (580 + o, top), (552 + o, top + 50), (532 + o, top + 50)], CYAN)
    hy = top + 25
    d.text(70, hy, "DESCRIPTION", 14.5, ("Cond", "B"), (255, 255, 255))
    d.text(674, hy, "QTY", 14.5, ("Cond", "B"), (255, 255, 255), align="C")
    d.text(815, hy, "UNIT PRICE", 14.5, ("Cond", "B"), (255, 255, 255), align="C")
    d.text(1043, hy, "AMOUNT", 14.5, ("Cond", "B"), (255, 255, 255), align="R")
    y = top + 55
    size = 13 if row_h >= 40 else 10
    for desc, qty, unit in lines:
        yc = y + row_h / 2
        d.text(70, yc, desc[:70], size)
        d.text(674, yc, _qty(qty), size, align="C")
        d.text(870, yc, _money(unit), size, align="R")
        d.text(1043, yc, _money(Decimal(qty) * Decimal(unit)), size, align="R")
        y += row_h
        d.line(52, y, 1057, y, NAVY if y >= rows_end else RULE, 0.9 if y >= rows_end else 0.5)

    # totals
    y = rows_end + 36
    sums = [("Subtotal", _money(subtotal))]
    if Decimal(shipping or 0):
        sums.append(("Shipping", _money(shipping)))
    sums.append(("Sales Tax", _money(tax)))
    for i, (k, v) in enumerate(sums):
        d.text(697, y, k, 13)
        d.text(1045, y, v, 13, align="R")
        if i < len(sums) - 1:
            d.line(697, y + 19, 1045, y + 19, RULE, 0.5)
        y += 41
    ty1, ty2 = y - 8, y + 47
    d.poly([(840, ty1), (1070, ty1), (1070, ty2), (820, ty2)], CYAN)
    d.poly([(640, ty1), (862, ty1), (832, ty2), (610, ty2)], NAVY)
    d.poly([(612, ty1), (636, ty1), (606, ty2), (590, ty2)], CYAN)
    d.text(727, (ty1 + ty2) / 2, "TOTAL", 17, ("Cond", "B"), (255, 255, 255), align="C")
    d.text(1050, (ty1 + ty2) / 2, _money(total), 19, ("Cond", "B"), (255, 255, 255), align="R")
    if Decimal(paid or 0):
        y = ty2 + 30
        d.text(697, y, "Paid", 12)
        d.text(1045, y, "-" + _money(paid), 12, align="R")
        d.text(697, y + 38, "Balance Due", 12, ("Bar", "B"))
        d.text(1045, y + 38, _money(Decimal(total) - Decimal(paid)), 12, ("Bar", "B"), align="R")

    # how to pay / notes
    sy = max(box_end + 33, 910)
    d.card(40, sy + 28, 535, pay_note, 12)
    d.tab(35, sy, 385, sy + 52, "HOW TO PAY", icon="card")
    if notes:
        d.card(575, sy + 28, 1070, notes, 12)
        d.tab(570, sy, 850, sy + 52, "NOTES", icon="clip")
    return bytes(pdf.output())

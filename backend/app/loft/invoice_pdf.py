"""HHIO parachute loft invoice PDF (Shannon's HHIO design, 2026-12-16).

The artwork (HHIO logo + mascot header, INVOICE banner, loft contact block, bear watermark, the INVOICE # / DATE /
DUE / TERMS label boxes, BILL TO / SHIP TO boxes and the mountain footer with the services strip) is one background
image, invoice_assets/hhio_bg.jpg, cut from the approved design with every per-invoice value removed. Continuation
pages (long invoices) use hhio_bg2.jpg: the same dark background and footer, no header. Everything that changes per
invoice is drawn on top with Barlow / Barlow Condensed (SIL OFL fonts shipped in app/mfg/invoice_assets).
Coordinates are template pixels (1103 x 1426, Letter shape).
"""
from __future__ import annotations

from pathlib import Path

ASSETS = Path(__file__).with_name("invoice_assets")
FONTS = Path(__file__).resolve().parent.parent / "mfg" / "invoice_assets"
S = 612 / 1103  # template px -> PDF pt
W, H = 1103, 1426
WHITE, INK, SUB = (255, 255, 255), (14, 26, 40), (60, 78, 96)
HEAD, HEAD2 = (11, 108, 186), (20, 160, 228)
ROW, ROW2, RULE, EDGE = (6, 27, 47), (9, 34, 58), (44, 86, 124), (88, 170, 228)
CYAN, LIGHT, SOFT = (0, 200, 250), (236, 242, 247), (150, 196, 226)
BAR, BAR_EDGE = (7, 29, 50), (70, 120, 165)
LIMIT = 1176  # lowest y content may reach (the mountain footer starts below)
COLS = (598, 718, 904)  # column rules: description | qty | unit price | amount


def available() -> bool:
    return (ASSETS / "hhio_bg.jpg").exists() and (FONTS / "barlow-latin-400-normal.ttf").exists()


def _p(v: float) -> float:
    return v * S


def _money(c) -> str:
    c = int(c or 0)
    return ("-" if c < 0 else "") + f"${abs(c) / 100:,.2f}"


class _Doc:
    def __init__(self):
        from fpdf import FPDF

        pdf = FPDF(unit="pt", format="Letter")
        pdf.set_auto_page_break(False)
        pdf.set_margins(0, 0, 0)
        for fam, style, fn in (("Bar", "", "barlow-latin-400-normal.ttf"), ("Bar", "B", "barlow-latin-700-normal.ttf"),
                               ("BarS", "", "barlow-latin-600-normal.ttf"), ("Cond", "", "barlow-condensed-latin-600-normal.ttf"),
                               ("Cond", "B", "barlow-condensed-latin-700-normal.ttf"), ("Cond", "BI", "barlow-condensed-latin-800-italic.ttf")):
            pdf.add_font(fam, style, str(FONTS / fn))
        self.pdf = pdf

    def page(self, first: bool):
        self.pdf.add_page()
        self.pdf.image(str(ASSETS / ("hhio_bg.jpg" if first else "hhio_bg2.jpg")), x=0, y=0, w=612, h=H * S)

    def text(self, x, y, s, size, font=("Bar", ""), color=WHITE, align="L", maxw=None):
        """y = vertical centre of the text, in template px. Long text is cut to maxw (px)."""
        pdf = self.pdf
        pdf.set_font(font[0], font[1], size)
        pdf.set_text_color(*color)
        s = str(s or "")
        if maxw:
            while s and pdf.get_string_width(s) > _p(maxw):
                s = s[:-2].rstrip() + "…" if len(s) > 2 else ""
                s = s.replace("……", "…")
        tw = pdf.get_string_width(s)
        h = size * 1.2
        x0 = _p(x) - (tw if align == "R" else tw / 2 if align == "C" else 0)
        pdf.set_xy(x0, _p(y) - h / 2)
        pdf.cell(tw + 1, h, s)

    def poly(self, pts, color, edge=None):
        self.pdf.set_fill_color(*color)
        if edge:
            self.pdf.set_draw_color(*edge)
            self.pdf.set_line_width(0.7)
        self.pdf.polygon([(_p(a), _p(b)) for a, b in pts], style="DF" if edge else "F")

    def rect(self, x1, y1, x2, y2, color):
        self.pdf.set_fill_color(*color)
        self.pdf.rect(_p(x1), _p(y1), _p(x2 - x1), _p(y2 - y1), style="F")

    def rrect(self, x1, y1, x2, y2, fill=None, edge=None, r=12, width=1.0, corners=True):
        pdf = self.pdf
        if fill:
            pdf.set_fill_color(*fill)
        if edge:
            pdf.set_draw_color(*edge)
            pdf.set_line_width(width)
        style = ("D" if edge else "") + ("F" if fill else "")
        pdf.rect(_p(x1), _p(y1), _p(x2 - x1), _p(y2 - y1), round_corners=corners, corner_radius=_p(r), style=style)

    def line(self, x1, y1, x2, y2, color, width=0.6):
        self.pdf.set_draw_color(*color)
        self.pdf.set_line_width(width)
        self.pdf.line(_p(x1), _p(y1), _p(x2), _p(y2))

    def lines_of(self, s, w, size) -> list[str]:
        self.pdf.set_font("Bar", "", size)
        return self.pdf.multi_cell(_p(w), size * 1.25, s, dry_run=True, output="LINES") if s else []


def _rows(inv: dict) -> list[dict]:
    out = []
    for g in inv.get("groups") or []:
        sub = (g.get("no") or "") + (f"  ·  Rig {g['rig_label']}" if g.get("rig_label") else "")
        for i, ln in enumerate(g["lines"]):
            desc = ln.get("description") or ""
            if ln.get("kind") == "part":
                desc = "Part: " + desc
            out.append({"desc": desc, "sub": sub if i == 0 and sub.strip() else "", "qty": ln.get("qty_s") or "1",
                        "unit": ln.get("unit_cents") if ln.get("unit_cents") is not None else ln.get("amount_cents"),
                        "amount": ln.get("amount_cents") or 0})
    return out


def _table_head(d: _Doc, top: float) -> float:
    d.rrect(22, top, 1081, top + 46, fill=HEAD, r=12, corners=("TOP_LEFT", "TOP_RIGHT"))
    d.poly([(560, top), (1081 - 12, top), (1081 - 12, top + 46), (530, top + 46)], HEAD2)
    d.rect(1081 - 12, top + 12, 1081, top + 46, HEAD2)
    d.pdf.set_fill_color(*HEAD2)
    d.pdf.rect(_p(1081 - 24), _p(top), _p(24), _p(30), round_corners=("TOP_RIGHT",), corner_radius=_p(12), style="F")
    yc = top + 24
    d.text(46, yc, "ITEM / DESCRIPTION", 15, ("Cond", "BI"))
    d.text(658, yc, "QTY", 15, ("Cond", "BI"), align="C")
    d.text(811, yc, "UNIT PRICE", 15, ("Cond", "BI"), align="C")
    d.text(1060, yc, "AMOUNT", 15, ("Cond", "BI"), align="R")
    return top + 46


def _row_h(r: dict) -> int:
    return 56 if r["sub"] else 42


def _draw_rows(d: _Doc, top: float, rows: list[dict]) -> float:
    y = top
    for i, r in enumerate(rows):
        h = _row_h(r)
        d.rect(23, y, 1080, y + h, ROW if i % 2 == 0 else ROW2)
        if r["sub"]:
            d.text(46, y + 20, r["desc"], 12.5, maxw=540)
            d.text(46, y + 41, r["sub"], 9.5, color=SOFT, maxw=540)
        else:
            d.text(46, y + h / 2, r["desc"], 12.5, maxw=540)
        yc = y + (20 if r["sub"] else h / 2)
        d.text(658, yc, r["qty"], 12.5, align="C")
        d.text(884, yc, _money(r["unit"]), 12.5, align="R")
        d.text(1060, yc, _money(r["amount"]), 12.5, align="R")
        y += h
        if i < len(rows) - 1:
            d.line(23, y, 1080, y, RULE, 0.5)
    return y


def _frame(d: _Doc, top: float, bottom: float, closed: bool) -> None:
    for x in COLS:
        d.line(x, top + 46, x, bottom, RULE, 0.6)
    pdf = d.pdf
    pdf.set_draw_color(*EDGE)
    pdf.set_line_width(1.1)
    if closed:
        pdf.rect(_p(22), _p(top), _p(1059), _p(bottom - top), round_corners=True, corner_radius=_p(12), style="D")
    else:
        d.line(22, top + 12, 22, bottom, EDGE, 1.1)
        d.line(1081, top + 12, 1081, bottom, EDGE, 1.1)


def _bar(d: _Doc, y: float, label: str, value: str, big: bool = False) -> float:
    """A slanted totals bar (SUBTOTAL / SALES TAX, or the bright TOTAL bar). Returns the next y."""
    if big:
        h = 62
        d.poly([(632, y), (1081, y), (1066, y + h), (612, y + h)], HEAD, edge=EDGE)
        d.poly([(870, y), (1081, y), (1066, y + h), (838, y + h)], HEAD2)
        d.text(676, y + h / 2, label, 22, ("Cond", "BI"))
        d.text(1056, y + h / 2, value, 23, ("Cond", "BI"), align="R")
        return y + h + 10
    h = 40
    d.poly([(628, y), (1081, y), (1074, y + h), (616, y + h)], BAR, edge=BAR_EDGE)
    d.poly([(628, y), (838, y), (814, y + h), (616, y + h)], (12, 52, 86))
    d.text(672, y + h / 2, label, 15, ("Cond", "BI"))
    d.text(1056, y + h / 2, value, 14.5, ("BarS", ""), align="R")
    return y + h + 7


def _bill_box(d: _Doc, x: float, c: dict, name: str) -> None:
    d.text(x, 603, name, 13.5, ("Bar", "B"), INK, maxw=430)
    rest = [t.strip() for t in str(c.get("address") or "").splitlines() if t.strip()]
    if c.get("phone"):
        rest.append(c["phone"])
    if c.get("email") and len(rest) < 3:
        rest.append(c["email"])
    y = 629
    for t in rest[:3]:
        d.text(x, y, t, 12, color=INK, maxw=430)
        y += 25


def render(inv: dict, brand: dict, today) -> bytes:
    d = _Doc()
    d.page(True)
    issued = inv.get("issued_on") or today
    due = inv.get("due_date")
    meta = (inv["invoice_number"], issued.strftime("%b %-d, %Y"),
            due.strftime("%b %-d, %Y") if due and due != issued else "On Receipt", inv.get("terms") or "Due on Receipt")
    for yc, v in zip((331, 383, 435, 487), meta):
        d.text(890, yc, v, 13.5, maxw=175)
    if inv.get("status") in ("paid", "void"):
        d.text(1075, 538, "PAID" if inv["status"] == "paid" else "VOID", 20, ("Cond", "BI"), CYAN if inv["status"] == "paid" else (255, 107, 107), align="R")
    c = inv.get("customer_row") or {}
    name = c.get("name") or inv.get("customer") or ""
    _bill_box(d, 52, c, name)
    _bill_box(d, 593, c, name)

    rows = _rows(inv)
    # what goes under the table: notes (left) and totals (right)
    notes = [t.strip(" •-\t") for t in str(inv.get("footer_notes") or "").splitlines() if t.strip(" •-\t")]
    if inv.get("notes"):
        notes += [t.strip() for t in str(inv["notes"]).splitlines() if t.strip()]
    pay = "Pay online with the Pay now link in your invoice email or in My Loft, or at the loft by cash, check or card."
    if inv.get("status") in ("open", "partial"):
        notes.append(pay)
    note_lines = sum(max(1, len(d.lines_of("• " + n, 500, 10.5))) for n in notes)
    notes_h = 46 + 18 + note_lines * 23 + 16 if notes else 0
    sums = [("SUBTOTAL", inv.get("subtotal_cents") or inv["amount_cents"]), ((inv.get("tax_label") or "Sales tax").upper(), inv.get("tax_cents") or 0)]
    paid = int(inv.get("paid_cents") or 0)
    tot_h = len(sums) * 47 + 72 + (2 * 47 if paid else 0)
    block_h = max(notes_h, tot_h)

    # split the rows into pages; the last page must also have room for the notes + totals
    first_top, cont_top = 727, 66
    pages, cur, y = [], [], first_top + 46
    for r in rows:
        if cur and y + _row_h(r) > LIMIT:
            pages.append(cur)
            cur, y = [], cont_top + 46
        cur.append(r)
        y += _row_h(r)
    if y + 24 + block_h > LIMIT:  # totals don't fit under the last rows: carry the last row over to a new page
        last = cur.pop() if len(cur) > 1 else None
        pages.append(cur)
        cur = [last] if last else []
    pages.append(cur)

    for n, chunk in enumerate(pages):
        if n:
            d.page(False)
            d.text(22, 40, f"{inv['invoice_number']}  ·  page {n + 1} of {len(pages)}", 12, ("Cond", "B"), SOFT)
        top = first_top if n == 0 else cont_top
        y = _table_head(d, top)
        end = _draw_rows(d, y, chunk) if chunk else y
        if not chunk:
            d.rect(23, end, 1080, end + 30, ROW)
            end += 30
        _frame(d, top, end, True)
        if n < len(pages) - 1:
            d.text(1081, end + 16, "Continued on the next page", 10, color=SOFT, align="R")

    # totals (right)
    ty = end + 24
    for k, v in sums:
        ty = _bar(d, ty, k, _money(v))
    ty = _bar(d, ty + 3, "TOTAL", _money(inv["amount_cents"]), big=True)
    if paid:
        ty = _bar(d, ty, "PAID", "-" + _money(paid))
        _bar(d, ty, "BALANCE DUE", _money(inv.get("balance_cents") or 0))
    # notes (left)
    if notes:
        ny = end + 24
        d.rrect(22, ny + 22, 575, ny + notes_h, fill=LIGHT, edge=(180, 205, 225), r=12, width=0.8)
        d.poly([(40, ny), (196, ny), (180, ny + 40), (24, ny + 40)], (10, 44, 78))
        for o in (0, 18):
            d.poly([(160 + o, ny + 8), (172 + o, ny + 8), (162 + o, ny + 34), (150 + o, ny + 34)], CYAN)
        d.text(50, ny + 20, "NOTES", 16, ("Cond", "BI"))
        pdf = d.pdf
        yy = ny + 58
        for n in notes:
            pdf.set_font("Bar", "", 10.5)
            pdf.set_text_color(*INK)
            pdf.set_xy(_p(42), _p(yy) - 10.5 * 0.62)
            pdf.multi_cell(_p(510), _p(23), "•  " + n, align="L")
            yy += max(1, len(d.lines_of("• " + n, 500, 10.5))) * 23
    return bytes(d.pdf.output())

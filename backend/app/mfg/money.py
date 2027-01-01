"""Money in and money out, for the Financial Dashboard, Financial Reports and the accountant export.

Every figure can be the whole company or one division (see books.DIVISIONS). Sales count when a customer invoice is
issued, costs when a vendor's invoice is dated, whether or not either has been paid yet. Cash in and cash out count
payments on the day they happened. Loan payments are cash out but not a cost. Void records are left out. Dates are Alaska's.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.mfg import books, terms
from app.mfg.books import ZERO

COLORS = ("#FF7A00", "#3B82F6", "#22C55E", "#F5C400", "#A855F7", "#38BDF8", "#E5484D", "#9CA3AF", "#14B8A6", "#F472B6", "#84CC16", "#64748B")


class Books:
    """Both divisions read once, then added up for any dates and either division."""

    def __init__(self, db: Session, side: str = ""):
        self.sales = books.sales(db, side)
        self.receipts = books.receipts(db, side)
        self.bills = books.bills(db, side)
        self.bill_payments = books.bill_payments(db, self.bills)

    def period(self, start: date, end: date, side: str = "") -> dict[str, Decimal]:
        """Totals from start to end, both days included."""
        on = lambda day: day is not None and start <= day <= end  # noqa: E731
        ours = lambda s: not side or s == side  # noqa: E731
        sales = sum((s.total for s in self.sales if s.issued and on(s.day) and ours(s.side)), ZERO)
        costs = sum((b.row.total for b in self.bills if b.is_cost and on(b.row.invoice_date) and ours(b.side)), ZERO)
        cash_in = sum((r.amount for r in self.receipts if not r.void and on(r.day) and ours(r.side)), ZERO)
        cash_out = sum((p.row.amount for p in self.bill_payments if not p.void and on(p.day) and ours(p.bill.side)), ZERO)
        return {"sales": sales, "costs": costs, "profit": sales - costs, "cash_in": cash_in, "cash_out": cash_out, "cash": cash_in - cash_out}

    def owed(self, side: str = "") -> dict[str, Any]:
        """What customers owe us and what we owe vendors, today."""
        today = terms.shop_date()
        due = [s for s in self.sales if s.balance > 0 and (not side or s.side == side)]
        owe = [b for b in self.bills if b.balance > 0 and (not side or b.side == side)]
        return {"to_us": sum((s.balance for s in due), ZERO), "to_us_late": sum((s.balance for s in due if s.late), ZERO), "to_us_count": len(due),
                "by_us": sum((b.balance for b in owe), ZERO), "by_us_late": sum((b.balance for b in owe if b.row.due_on < today), ZERO), "by_us_count": len(owe)}

    def costs_by_category(self, start: date, end: date, loans: bool = False) -> list[tuple[str, Decimal]]:
        out: dict[str, Decimal] = {}
        for b in self.bills:
            if (b.is_cost or (loans and b.row.status != "void")) and start <= b.row.invoice_date <= end:
                out[b.category] = out.get(b.category, ZERO) + b.row.total
        return sorted(out.items(), key=lambda kv: -kv[1])

    def recent(self, limit: int = 12) -> list[dict[str, Any]]:
        """Newest first: customer invoices, payments received, vendor invoices, payments to vendors."""
        rows = [{"at": s.at, "day": s.day, "icon": "file-text", "type": "Invoice", "ref": s.number, "href": s.href, "who": s.customer, "amount": s.total,
                 "status": s.state, "side": s.side} for s in self.sales if s.issued and s.at]
        rows += [{"at": r.at, "day": r.day, "icon": "credit-card", "type": "Payment received", "ref": r.method, "href": r.href, "who": r.customer,
                  "amount": r.amount, "status": "Received", "side": r.side} for r in self.receipts if not r.void]
        rows += [{"at": books._noon(b.row.invoice_date), "day": b.row.invoice_date, "icon": "package", "type": "Vendor invoice", "ref": b.row.vendor_number,
                  "href": b.href, "who": b.vendor, "amount": -b.row.total, "status": b.state, "side": b.side} for b in self.bills if b.row.status != "void"]
        rows += [{"at": p.row.paid_at, "day": p.day, "icon": "send", "type": "Paid vendor", "ref": p.method, "href": p.bill.href, "who": p.bill.vendor,
                  "amount": -p.row.amount, "status": "Paid", "side": p.bill.side} for p in self.bill_payments if not p.void]
        return sorted(rows, key=lambda r: r["at"], reverse=True)[:limit]


def _months(today: date, count: int) -> list[date]:
    y, m, out = today.year, today.month, []
    for _ in range(count):
        out.append(date(y, m, 1))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


def month_bounds(count: int) -> list[tuple[date, date]]:
    """The last months, oldest first, up to today."""
    today = terms.shop_date()
    months = _months(today, count)
    return [(m, months[i + 1] - timedelta(days=1) if i + 1 < len(months) else today) for i, m in enumerate(months)]


def year_start() -> date:
    return _months(terms.shop_date(), 12)[0]


def period(db: Session, start: date, end: date, side: str = "") -> dict[str, Decimal]:
    return Books(db, side).period(start, end)


def owed(db: Session, side: str = "") -> dict[str, Any]:
    return Books(db, side).owed()


def costs_by_category(db: Session, start: date, end: date, side: str = "", loans: bool = False) -> list[tuple[str, Decimal]]:
    """Largest first. Loan payments are not costs; loans=True lists them too."""
    return Books(db, side).costs_by_category(start, end, loans)


def divisions(b: Books, start: date, end: date, fmt) -> list[dict[str, str]]:
    """One row for each division and the company total. Needs Books for the whole company."""
    out = []
    for side in (*books.DIVISIONS, ""):
        f, due = b.period(start, end, side), b.owed(side)
        out.append({"side": side, "name": books.DIVISIONS.get(side, f"{books.COMPANY_SHORT} total"), "loss": f["profit"] < 0, "to_us": fmt(due["to_us"]),
                    "by_us": fmt(due["by_us"]), **{k: fmt(f[k]) for k in ("sales", "costs", "profit", "cash_in", "cash_out")}})
    return out


def dashboard(db: Session, fmt, side: str = "") -> dict[str, Any]:
    """Template values for the Financial Dashboard. fmt turns an amount into text."""
    today = terms.shop_date()
    b = Books(db, side)
    bounds = month_bounds(6)
    figures = [b.period(first, last) for first, last in bounds]
    sales, costs = [max(float(f["sales"]), 0.0) for f in figures], [float(f["costs"]) for f in figures]
    profit = [float(f["profit"]) for f in figures]
    top = max(sales + costs + [1.0])
    year = b.period(year_start(), today)
    last30 = b.period(today - timedelta(days=29), today)
    due = b.owed()
    cats = b.costs_by_category(year_start(), today)
    spent = sum((v for _, v in cats), ZERO)
    shares = [(COLORS[n % len(COLORS)], name, round(float(v / spent * 100), 1), fmt(v)) for n, (name, v) in enumerate(cats)] if spent else []
    state: dict[str, list] = {k: [0, ZERO] for k in ("Draft", "Unpaid", "Partly Paid", "Overdue", "Paid")}
    for s in b.sales:
        if s.state in state:
            state[s.state][0] += 1
            state[s.state][1] += s.total if s.state in ("Draft", "Paid") else s.balance
    tone = {"Draft": "", "Unpaid": "o", "Partly Paid": "o", "Overdue": "r", "Paid": "g"}
    late = lambda v: f"{fmt(v)} overdue" if v else "Nothing overdue"  # noqa: E731
    return {
        "FIN_KPI": [
            ("trending-up", "Sales", fmt(year["sales"]), "", "Last 12 months"),
            ("package", "Costs", fmt(year["costs"]), "", "Last 12 months"),
            ("scale", "Profit", fmt(year["profit"]), "r" if year["profit"] < 0 else "g", "Sales less costs"),
            ("arrow-down", "Owed to You", fmt(due["to_us"]), "", late(due["to_us_late"])),
            ("arrow-up", "You Owe Vendors", fmt(due["by_us"]), "", late(due["by_us_late"])),
            ("dollar-sign", "Net Cash", fmt(last30["cash"]), "r" if last30["cash"] < 0 else "g", "Last 30 days"),
        ],
        "FIN_DIVISIONS": [] if side else divisions(b, year_start(), today, fmt),
        "FIN_MONTHS": [first.strftime("%b") for first, _ in bounds],
        "FIN_REV": sales,
        "FIN_COST": costs,
        "FIN_PROFIT": profit if min(profit) >= 0 else None,
        "FIN_BAR_MAX": top,
        "FIN_TICKS": ["$0", fmt(Decimal(str(round(top / 2, 2)))), fmt(Decimal(str(round(top, 2))))],
        "FIN_COSTS": shares,
        "FIN_COST_LABEL": fmt(spent),
        "FIN_INV_STATUS": [(k, fmt(v), f"{n} invoice{'' if n == 1 else 's'}", tone[k]) for k, (n, v) in state.items() if n],
        "FIN_TX": [(f"{r['day']:%b} {r['day'].day}", r["icon"], r["type"], r["ref"], r["who"], fmt(r["amount"]), r["status"], r["href"], r["amount"] < 0,
                    books.name(r["side"])) for r in b.recent()],
        "FIN_30": [
            ("file-text", "Invoiced to customers", fmt(last30["sales"]), "", ""),
            ("credit-card", "Received from customers", fmt(last30["cash_in"]), "", "g"),
            ("package", "Invoiced by vendors", fmt(last30["costs"]), "", ""),
            ("send", "Paid to vendors", fmt(last30["cash_out"]), "", ""),
        ],
    }

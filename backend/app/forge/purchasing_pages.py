"""Forge > Purchasing: purchase orders, vendors, vendor invoices and spending. Pages and their form posts.

Registered before the other Forge page routers, so these win over /forge/purchasing/{section}.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.forge import north_live as live
from app.forge.north_actions import _opt, _run, _uuid, actor
from app.forge.north_ui import render_page
from app.forge.router import reader
from app.mfg import books, po_doc, purchasing, terms
from app.mfg.business_models import MfgInventoryItem, MfgPurchaseOrder
from app.mfg.models import MfgStorageLocation, MfgSupplier, MfgUnit
from app.mfg.purchasing_models import MfgVendorInvoice, MfgVendorPayment
from app.models import User

router = APIRouter(include_in_schema=False)
P = "/forge/purchasing"
money, day = live.fmt_money, live.fmt_date
ZERO = Decimal("0.00")


def _n(value) -> str:
    return format(Decimal(value or 0).normalize(), "f")


def _iso(value: str | None, name: str) -> date | None:
    if not (value or "").strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise purchasing.PurchasingError(f"{name} isn't a date") from exc


def _page(request: Request, tpl: str, sub: str, title: str, user: User, **ctx: Any):
    ctx.update(title=title, sub=sub, FORM_TERMS=terms.OPTIONS, FORM_COST_CATEGORIES=list(purchasing.CATEGORIES.items()), FORM_DIVISIONS=list(books.DIVISIONS.items()),
               FORM_TODAY=terms.shop_date().isoformat())
    return render_page(request, tpl, active="purchasing", ctx=ctx, user=user)


def _vendor_options(db: Session) -> list[tuple[str, str]]:
    return [(str(v.id), v.name) for v in db.scalars(select(MfgSupplier).where(MfgSupplier.active.is_(True)).order_by(func.lower(MfgSupplier.name))).all()]


def _404(fn):
    try:
        return fn()
    except purchasing.PurchasingError as exc:
        raise HTTPException(status_code=404, detail="Not found") from exc


def _po_rows(db: Session, orders, names: dict) -> list[dict[str, Any]]:
    out = []
    for po in orders:
        rows = purchasing.lines(db, po)
        ordered = sum((Decimal(r.quantity) for r in rows), Decimal(0))
        got = sum((Decimal(r.qty_received) for r in rows), Decimal(0))
        out.append({
            "no": po.number, "vendor": names.get(po.supplier_id, ""), "vendor_id": str(po.supplier_id),
            "what": (rows[0].description + (f" +{len(rows) - 1} more" if len(rows) > 1 else "")) if rows else "Nothing on it yet",
            "total": money(purchasing.totals(po, rows)["total"]), "billed": money(purchasing.billed_on(db, po)["total"]),
            "status": purchasing.PO_STATUS.get(po.status, po.status), "date": day(po.order_date or po.created_at), "expected": day(po.expected_on),
            "got": f"{_n(got)} of {_n(ordered)}" if rows and po.status not in ("draft", "cancelled") else live.MISSING,
            "late": po.status in purchasing.OPEN_PO and po.expected_on is not None and po.expected_on < terms.shop_date(),
            "sent": bool(po.sent_at), "division": books.name(po.division),
        })
    return out


def _invoice_rows(rows, paid: dict, names: dict, orders: dict) -> list[dict[str, Any]]:
    return [{
        "no": r.number, "vendor_number": r.vendor_number, "vendor": names.get(r.supplier_id, ""), "vendor_id": str(r.supplier_id),
        "po": orders.get(r.purchase_order_id, ""), "date": day(r.invoice_date), "due": day(r.due_on), "for": purchasing.CATEGORIES.get(r.category, r.category), "division": books.name(r.division),
        "total": money(r.total), "balance": money(purchasing.balance(r, paid.get(r.id))) if r.status != "void" else live.MISSING,
        "status": purchasing.invoice_state(r, paid.get(r.id)),
    } for r in rows]


def _names(db: Session) -> dict:
    return {v.id: v.name for v in db.scalars(select(MfgSupplier)).all()}


def _order_numbers(db: Session) -> dict:
    return dict(db.execute(select(MfgPurchaseOrder.id, MfgPurchaseOrder.number)).all())


# ---------------------------------------------------------------- purchase orders


@router.get(P)
def orders_page(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    found = db.scalars(select(MfgPurchaseOrder).order_by(MfgPurchaseOrder.created_at.desc()).limit(300)).all()
    rows = _po_rows(db, found, _names(db))
    count = lambda *s: sum(1 for r in rows if r["status"] in s)  # noqa: E731
    return _page(request, "purchase_orders", "orders", "Purchase Orders", user, ORDERS=rows, FORM_VENDORS=_vendor_options(db), PO_STATS=[
        ("file-text", str(count("Draft")), "Drafts", "orange"), ("truck", str(count("Ordered", "Partly Received")), "On the Way", "blue"),
        ("triangle-alert", str(sum(1 for r in rows if r["late"])), "Late", "red")])


@router.get(P + "/orders/{number}")
def order_page(request: Request, number: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    po = _404(lambda: purchasing.order(db, number))
    who = db.get(MfgSupplier, po.supplier_id)
    rows = purchasing.lines(db, po)
    units = {u.id: u for u in db.scalars(select(MfgUnit).order_by(MfgUnit.name)).all()}
    items = {i.id: i for i in db.scalars(select(MfgInventoryItem).order_by(MfgInventoryItem.code)).all()}
    sums = purchasing.totals(po, rows)
    billed = purchasing.billed_on(db, po)
    state = purchasing.PO_STATUS.get(po.status, po.status)
    bills = db.scalars(select(MfgVendorInvoice).where(MfgVendorInvoice.purchase_order_id == po.id).order_by(MfgVendorInvoice.invoice_date)).all()
    v = {
        "no": po.number, "status": state, "draft": state == "Draft", "open": po.status in purchasing.OPEN_PO, "status_raw": po.status,
        "vendor": who.name, "vendor_id": str(who.id), "division": po.division, "email": who.email or "", "no_email": po_doc.can_email(db, po),
        "ordered": day(po.order_date), "expected": day(po.expected_on), "expected_raw": po.expected_on.isoformat() if po.expected_on else "",
        "terms": terms.label(po.payment_terms), "terms_code": po.payment_terms or terms.DEFAULT, "ship_via": po.shipping_method or "", "ref": po.supplier_reference or "",
        "ship_to": po.ship_to or purchasing.SHIP_TO, "notes": po.notes or "", "sent": f"{live.fmt_dt(po.sent_at)} to {po.sent_to}" if po.sent_at else "",
        "shipping_raw": f"{po.shipping_amount:.2f}", "tax_raw": f"{po.tax_amount:.2f}",
        "subtotal": money(sums["subtotal"]), "shipping": money(sums["shipping"]), "tax": money(sums["tax"]), "total": money(sums["total"]),
        "unpriced": purchasing.unpriced(rows), "billed": money(billed["total"]), "can_bill": po.status in (*purchasing.OPEN_PO, "received", "closed"),
        "lines": [{
            "id": str(r.id), "what": r.description, "code": items[r.item_id].code if r.item_id in items else "", "part": r.supplier_part_number or "",
            "qty": f"{_n(r.quantity)} {units[r.unit_id].code}", "price": "To confirm" if r.unit_price is None else purchasing.price_text(r.unit_price),
            "amount": live.MISSING if r.unit_price is None else money(purchasing.line_amount(r)), "got": _n(r.qty_received),
            "left": _n(max(Decimal(r.quantity) - Decimal(r.qty_received), Decimal(0))),
        } for r in rows],
    }
    return _page(request, "purchase_order", "orders", po.number, user, v=v,
                 BILLS=_invoice_rows(bills, purchasing.paid_by_invoice(db), _names(db), {po.id: po.number}),
                 FORM_ITEMS=[(str(i.id), f"{i.code} — {i.name}") for i in items.values() if i.active],
                 FORM_UNITS=[(u.code, u.name) for u in units.values()],
                 FORM_LOCATIONS=[(str(x.id), x.name) for x in db.scalars(select(MfgStorageLocation).order_by(MfgStorageLocation.name)).all()])


@router.post(P + "/orders")
def new_order(request: Request, supplier_id: Annotated[str, Form()] = "", db: Session = Depends(get_db), user: User = Depends(actor("mfg.purchasing"))):
    def go() -> str:
        po = purchasing.create_order(db, _uuid(supplier_id), user.id)
        return f"{po.number} started. Add what you are ordering|{P}/orders/{po.number}"

    return _run(request, P, go)


@router.post(P + "/orders/{number}/details")
def save_order(
    request: Request, number: str, payment_terms: Annotated[str, Form()], expected_on: Annotated[str, Form()] = "", shipping_method: Annotated[str, Form()] = "",
    supplier_reference: Annotated[str, Form()] = "", shipping_amount: Annotated[str, Form()] = "", tax_amount: Annotated[str, Form()] = "",
    ship_to: Annotated[str, Form()] = "", notes: Annotated[str, Form()] = "", division: Annotated[str, Form()] = "", db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.purchasing")),
):
    def go() -> str:
        purchasing.update_order(db, number, {
            "payment_terms": payment_terms, "division": division, "expected_on": _iso(expected_on, "Needed by"), "shipping_method": shipping_method, "supplier_reference": supplier_reference,
            "shipping_amount": shipping_amount, "tax_amount": tax_amount, "ship_to": ship_to.replace("\r", ""), "notes": notes.replace("\r", "")})
        return f"{number} saved"

    return _run(request, f"{P}/orders/{number}", go)


@router.post(P + "/orders/{number}/lines")
def new_line(
    request: Request, number: str, quantity: Annotated[str, Form()], item_id: Annotated[str, Form()] = "", description: Annotated[str, Form()] = "",
    unit: Annotated[str, Form()] = "", unit_price: Annotated[str, Form()] = "", supplier_part_number: Annotated[str, Form()] = "",
    db: Session = Depends(get_db), _: User = Depends(actor("mfg.purchasing")),
):
    def go() -> str:
        row = purchasing.add_line(db, number, {"item_id": _uuid(item_id), "description": description, "quantity": quantity, "unit": unit,
                                               "unit_price": unit_price, "supplier_part_number": supplier_part_number})
        return f"{row.description} added"

    return _run(request, f"{P}/orders/{number}", go)


@router.post(P + "/orders/{number}/lines/{line_id}/remove")
def drop_line(request: Request, number: str, line_id: UUID, db: Session = Depends(get_db), _: User = Depends(actor("mfg.purchasing"))):
    def go() -> str:
        purchasing.remove_line(db, number, line_id)
        return "Line removed"

    return _run(request, f"{P}/orders/{number}", go)


@router.get(P + "/orders/{number}/pdf")
def order_pdf(number: str, db: Session = Depends(get_db), _: User = Depends(actor("mfg.purchasing"))):
    po = _404(lambda: purchasing.order(db, number))
    return Response(po_doc.po_pdf(db, po), media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="Hoodoo-{po.number}.pdf"'})


@router.post(P + "/orders/{number}/send")
def send_order(request: Request, number: str, db: Session = Depends(get_db), user: User = Depends(actor("mfg.approve"))):
    """Approve & Email: marks a draft ordered, then emails the PDF. On an ordered one it emails it again."""
    def go() -> str:
        po = purchasing.order(db, number)
        if po.status == "cancelled":
            raise purchasing.PurchasingError("A cancelled purchase order can't be sent")
        reason = po_doc.can_email(db, po)
        if reason:
            raise purchasing.PurchasingError(f"Not sent: {reason}")
        again = purchasing.PO_STATUS[po.status] != "Draft"
        if not again:
            po = purchasing.place(db, number, user.id)
        ok, info = po_doc.email_po(db, po)
        if not ok:
            raise purchasing.PurchasingError(f"{number} {'was not emailed' if again else 'is marked ordered, but the email did not go'}: {info}. Press Email Again")
        return f"{number} emailed to {info}"

    return _run(request, f"{P}/orders/{number}", go)


@router.post(P + "/orders/{number}/place")
def place_order(request: Request, number: str, db: Session = Depends(get_db), user: User = Depends(actor("mfg.approve"))):
    def go() -> str:
        purchasing.place(db, number, user.id)
        return f"{number} marked ordered. Nothing was emailed"

    return _run(request, f"{P}/orders/{number}", go)


@router.post(P + "/orders/{number}/cancel")
def cancel_order(request: Request, number: str, db: Session = Depends(get_db), user: User = Depends(actor("mfg.approve"))):
    def go() -> str:
        purchasing.cancel(db, number, user.id)
        return f"{number} cancelled. The vendor was not told"

    return _run(request, f"{P}/orders/{number}", go)


@router.post(P + "/orders/{number}/close")
def close_order(request: Request, number: str, db: Session = Depends(get_db), user: User = Depends(actor("mfg.approve"))):
    def go() -> str:
        purchasing.close(db, number, user.id)
        return f"{number} closed"

    return _run(request, f"{P}/orders/{number}", go)


@router.post(P + "/orders/{number}/receive")
async def receive_order(request: Request, number: str, db: Session = Depends(get_db), user: User = Depends(actor("mfg.inventory"))):
    form = await request.form()

    def go() -> str:
        po = purchasing.receive(db, number, {k[4:]: str(v) for k, v in form.items() if k.startswith("qty_")}, location_id=_uuid(str(form.get("location_id") or "")),
                                packing_slip=str(form.get("packing_slip") or ""), user_id=user.id)
        return f"Received. {number} is now {purchasing.PO_STATUS[po.status]}"

    return _run(request, f"{P}/orders/{number}", go)


# ---------------------------------------------------------------- vendors


def _vendor_values(v: MfgSupplier) -> dict[str, Any]:
    return {"id": str(v.id), "name": v.name, "contact_name": v.contact_name or "", "email": v.email or "", "phone": v.phone or "", "address": v.address or "",
            "account_number": v.account_number or "", "website": v.website or "", "payment_terms": v.payment_terms, "category": v.category or "", "division": v.division,
            "notes": v.notes or "", "active": v.active, "terms": terms.label(v.payment_terms)}


@router.get(P + "/vendors")
@router.get(P + "/suppliers")
def vendors_page(request: Request, db: Session = Depends(get_db), user: User = Depends(reader)):
    paid = purchasing.paid_by_invoice(db)
    owed, spent = {}, {}
    for b in db.scalars(select(MfgVendorInvoice).where(MfgVendorInvoice.status != "void")).all():
        owed[b.supplier_id] = owed.get(b.supplier_id, ZERO) + purchasing.balance(b, paid.get(b.id))
        spent[b.supplier_id] = spent.get(b.supplier_id, ZERO) + b.total
    open_pos = dict(db.execute(select(MfgPurchaseOrder.supplier_id, func.count()).where(MfgPurchaseOrder.status.in_(purchasing.OPEN_PO))
                               .group_by(MfgPurchaseOrder.supplier_id)).all())
    rows = [{**_vendor_values(v), "open": open_pos.get(v.id, 0), "owed": money(owed.get(v.id, ZERO)), "spent": money(spent.get(v.id, ZERO))}
            for v in db.scalars(select(MfgSupplier).order_by(func.lower(MfgSupplier.name))).all()]
    return _page(request, "vendors", "vendors", "Vendors", user, VENDORS=rows)


@router.get(P + "/vendors/{vendor_id}")
def vendor_page(request: Request, vendor_id: UUID, db: Session = Depends(get_db), user: User = Depends(reader)):
    who = _404(lambda: purchasing.vendor(db, vendor_id))
    names = {who.id: who.name}
    paid = purchasing.paid_by_invoice(db)
    pos = db.scalars(select(MfgPurchaseOrder).where(MfgPurchaseOrder.supplier_id == who.id).order_by(MfgPurchaseOrder.created_at.desc()).limit(100)).all()
    bills = db.scalars(select(MfgVendorInvoice).where(MfgVendorInvoice.supplier_id == who.id)
                       .order_by(MfgVendorInvoice.invoice_date.desc(), MfgVendorInvoice.number.desc())).all()
    good = [b for b in bills if b.status != "void"]
    return _page(request, "vendor", "vendors", who.name, user, v=_vendor_values(who), ORDERS=_po_rows(db, pos, names),
                 BILLS=_invoice_rows(bills[:100], paid, names, _order_numbers(db)),
                 OWED=money(sum((purchasing.balance(b, paid.get(b.id)) for b in good), ZERO)), SPENT=money(sum((b.total for b in good), ZERO)))


def _vendor_form(
    name: Annotated[str, Form()] = "", contact_name: Annotated[str, Form()] = "", email: Annotated[str, Form()] = "", phone: Annotated[str, Form()] = "",
    address: Annotated[str, Form()] = "", account_number: Annotated[str, Form()] = "", website: Annotated[str, Form()] = "", payment_terms: Annotated[str, Form()] = "",
    category: Annotated[str, Form()] = "", notes: Annotated[str, Form()] = "", active: Annotated[str, Form()] = "", division: Annotated[str, Form()] = "",
) -> dict:
    return {"name": name, "contact_name": contact_name, "email": email, "phone": phone, "address": address.replace("\r", ""), "account_number": account_number,
            "website": website, "payment_terms": payment_terms, "category": category, "notes": notes.replace("\r", ""), "active": active, "division": division}


@router.post(P + "/vendors")
def new_vendor(request: Request, data: dict = Depends(_vendor_form), db: Session = Depends(get_db), _: User = Depends(actor("mfg.purchasing"))):
    def go() -> str:
        row = purchasing.save_vendor(db, None, data)
        return f"{row.name} added|{P}/vendors/{row.id}"

    return _run(request, f"{P}/vendors", go)


@router.post(P + "/vendors/{vendor_id}")
def edit_vendor(request: Request, vendor_id: UUID, data: dict = Depends(_vendor_form), db: Session = Depends(get_db), _: User = Depends(actor("mfg.purchasing"))):
    def go() -> str:
        return f"{purchasing.save_vendor(db, vendor_id, data).name} saved"

    return _run(request, f"{P}/vendors/{vendor_id}", go)


# ---------------------------------------------------------------- vendor invoices


@router.get(P + "/invoices")
def invoices_page(request: Request, po: str = "", vendor: str = "", side: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    """The list, and the form for entering one. ?po= or ?vendor= opens the form filled in."""
    paid = purchasing.paid_by_invoice(db)
    side = books.clean(side)
    found = select(MfgVendorInvoice).order_by(MfgVendorInvoice.invoice_date.desc(), MfgVendorInvoice.number.desc()).limit(300)
    rows = db.scalars(found.where(MfgVendorInvoice.division == side) if side else found).all()
    from app.forge.north_adapters_p010 import side_filter
    from app.mfg.money import Books

    today = terms.shop_date()
    money_side = Books(db, side)
    due = money_side.owed()
    values: dict[str, Any] = {"payment_terms": terms.DEFAULT, "category": "materials", "invoice_date": today.isoformat(), "division": side or "forge"}
    source = db.scalar(select(MfgPurchaseOrder).where(MfgPurchaseOrder.number == po)) if po else None
    who = db.get(MfgSupplier, source.supplier_id) if source else None
    if who is None and vendor:
        try:
            who = db.get(MfgSupplier, UUID(vendor))
        except ValueError:
            who = None
    if who is not None:
        values.update(supplier_id=str(who.id), payment_terms=who.payment_terms, category=who.category or "materials", division=who.division)
    if source is not None:
        sums, billed = purchasing.totals(source, purchasing.lines(db, source)), purchasing.billed_on(db, source)
        rest = {k: max(sums[k] - billed[k], ZERO) for k in ("subtotal", "shipping", "tax")}
        values.update(po=source.number, division=source.division, vendor=who.name, payment_terms=source.payment_terms or who.payment_terms, subtotal=f"{rest['subtotal']:.2f}" if rest["subtotal"] else "",
                      shipping_amount=f"{rest['shipping']:.2f}" if rest["shipping"] else "", tax_amount=f"{rest['tax']:.2f}" if rest["tax"] else "")
    month = money_side.period(today.replace(day=1), today)
    return _page(request, "vendor_invoices", "invoices", "Vendor Invoices", user, BILLS=_invoice_rows(rows, paid, _names(db), _order_numbers(db)),
                 **side_filter(side), FORM_VENDORS=_vendor_options(db), NEW=values, OPEN_FORM=bool(source or who),
                 BILL_STATS=[("dollar-sign", money(due["by_us"]), "You Owe", "orange"), ("triangle-alert", money(due["by_us_late"]), "Overdue", "red"),
                             ("send", money(month["cash_out"]), f"Paid in {today:%B}", "green")])


@router.get(P + "/invoices/{number}")
def invoice_page(request: Request, number: str, db: Session = Depends(get_db), user: User = Depends(reader)):
    from app.mfg.sales import CARD_BRANDS

    row = _404(lambda: purchasing.invoice(db, number))
    who = db.get(MfgSupplier, row.supplier_id)
    po = db.get(MfgPurchaseOrder, row.purchase_order_id) if row.purchase_order_id else None
    paid = purchasing.paid_by_invoice(db, [row.id]).get(row.id, ZERO)
    left = purchasing.balance(row, paid)
    methods = purchasing.pay_methods()
    payments = db.scalars(select(MfgVendorPayment).where(MfgVendorPayment.vendor_invoice_id == row.id).order_by(MfgVendorPayment.paid_at)).all()
    v = {
        "no": row.number, "division": books.name(row.division), "vendor_number": row.vendor_number, "vendor": who.name, "vendor_id": str(who.id), "po": po.number if po else "",
        "status": purchasing.invoice_state(row, paid), "void": row.status == "void", "void_reason": row.void_reason or "", "date": day(row.invoice_date),
        "due": day(row.due_on), "terms": terms.label(row.payment_terms), "for": purchasing.CATEGORIES.get(row.category, row.category), "notes": row.notes or "",
        "subtotal": money(row.subtotal), "shipping": money(row.shipping_amount), "tax": money(row.tax_amount), "total": money(row.total), "paid": money(paid),
        "balance": money(left), "balance_raw": f"{left:.2f}", "owed": left > 0, "can_edit": row.status != "void" and paid == 0, "files": purchasing.files(row),
        "edit": {"division": row.division, "payment_terms": row.payment_terms, "category": row.category, "invoice_date": row.invoice_date.isoformat(), "due_on": row.due_on.isoformat(),
                 "vendor_number": row.vendor_number, "subtotal": f"{row.subtotal:.2f}", "shipping_amount": f"{row.shipping_amount:.2f}", "tax_amount": f"{row.tax_amount:.2f}",
                 "notes": row.notes or ""},
        "payments": [{
            "id": str(p.id), "date": day(p.paid_at), "method": methods.get(p.method, p.method), "amount": money(p.amount), "void": p.voided_at is not None,
            "details": " · ".join(x for x in (
                (f"Check #{p.external_reference}" if p.method == "check" else p.external_reference) if p.external_reference else "", p.bank_name,
                " ".join(x for x in (p.card_brand, f"ending {p.card_last4}" if p.card_last4 else "") if x), p.note,
                f"Void: {p.void_reason}" if p.voided_at else "") if x) or live.MISSING,
        } for p in payments],
    }
    return _page(request, "vendor_invoice", "invoices", f"{who.name} {row.vendor_number}", user, v=v, FORM_METHODS=list(methods.items()),
                 FORM_CARD_BRANDS=[(b, b) for b in CARD_BRANDS])


def _invoice_form(
    vendor_number: Annotated[str, Form()] = "", supplier_id: Annotated[str, Form()] = "", po: Annotated[str, Form()] = "", invoice_date: Annotated[str, Form()] = "",
    due_on: Annotated[str, Form()] = "", payment_terms: Annotated[str, Form()] = "", category: Annotated[str, Form()] = "", subtotal: Annotated[str, Form()] = "",
    shipping_amount: Annotated[str, Form()] = "", tax_amount: Annotated[str, Form()] = "", notes: Annotated[str, Form()] = "",
    division: Annotated[str, Form()] = "",
) -> dict:
    return {"vendor_number": vendor_number, "division": division, "supplier_id": supplier_id, "po": po.strip(), "invoice_date": invoice_date, "due_on": due_on, "payment_terms": payment_terms,
            "category": category, "subtotal": subtotal, "shipping_amount": shipping_amount, "tax_amount": tax_amount, "notes": notes.replace("\r", "")}


def _typed(data: dict) -> dict:
    return {**data, "supplier_id": _uuid(data["supplier_id"]), "invoice_date": _iso(data["invoice_date"], "Invoice date"), "due_on": _iso(data["due_on"], "Due date")}


@router.post(P + "/invoices")
def new_invoice(request: Request, data: dict = Depends(_invoice_form), file: Annotated[UploadFile | None, File()] = None, db: Session = Depends(get_db),
                user: User = Depends(actor("mfg.purchasing"))):
    blob = file.file.read(purchasing.MAX_FILE + 1) if file is not None and file.filename else b""

    def go() -> str:
        if file is not None and file.filename:
            purchasing.check_file(file.filename, blob)
        row = purchasing.save_invoice(db, None, _typed(data), user.id)
        if blob:
            purchasing.add_file(row, file.filename, blob)
        return f"Invoice {row.vendor_number} entered, ${row.total:,.2f} due {day(row.due_on)}|{P}/invoices/{row.number}"

    return _run(request, f"{P}/invoices" + (f"?po={data['po']}" if data["po"].startswith("PO-") and data["po"][3:].isdigit() else ""), go)


@router.post(P + "/invoices/{number}")
def edit_invoice(request: Request, number: str, data: dict = Depends(_invoice_form), db: Session = Depends(get_db), user: User = Depends(actor("mfg.purchasing"))):
    def go() -> str:
        purchasing.save_invoice(db, number, _typed(data), user.id)
        return "Invoice saved"

    return _run(request, f"{P}/invoices/{number}", go)


@router.post(P + "/invoices/{number}/files")
def attach(request: Request, number: str, file: Annotated[UploadFile, File()], db: Session = Depends(get_db), _: User = Depends(actor("mfg.purchasing"))):
    blob = file.file.read(purchasing.MAX_FILE + 1)

    def go() -> str:
        return f"{purchasing.add_file(purchasing.invoice(db, number), file.filename or '', blob)} attached"

    return _run(request, f"{P}/invoices/{number}", go)


@router.get(P + "/invoices/{number}/files/{name}")
def invoice_file(number: str, name: str, db: Session = Depends(get_db), _: User = Depends(reader)):
    path = purchasing.file_path(_404(lambda: purchasing.invoice(db, number)), name)
    if path is None:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, filename=name, content_disposition_type="inline", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.post(P + "/invoices/{number}/void")
def void_invoice(request: Request, number: str, reason: Annotated[str, Form()] = "", db: Session = Depends(get_db), _: User = Depends(actor("mfg.approve"))):
    def go() -> str:
        row = purchasing.void_invoice(db, number, reason)
        return f"Invoice {row.vendor_number} voided"

    return _run(request, f"{P}/invoices/{number}", go)


@router.post(P + "/invoices/{number}/payments")
def pay_invoice(
    request: Request, number: str, method: Annotated[str, Form()], amount: Annotated[str, Form()], received_on: Annotated[str, Form()] = "",
    reference: Annotated[str, Form()] = "", card_brand: Annotated[str, Form()] = "", card_last4: Annotated[str, Form()] = "", bank_name: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "", db: Session = Depends(get_db), user: User = Depends(actor("mfg.purchasing")),
):
    def go() -> str:
        payment = purchasing.pay(db, number, {"method": method, "amount": amount, "received_on": _iso(received_on, "Date paid"), "external_reference": _opt(reference),
                                              "card_brand": card_brand, "card_last4": card_last4, "bank_name": bank_name, "note": note}, user.id)
        row = purchasing.invoice(db, number)
        left = purchasing.balance(row, purchasing.paid_by_invoice(db, [row.id]).get(row.id))
        return f"${payment.amount:,.2f} recorded. " + ("This invoice is paid" if left <= 0 else f"${left:,.2f} still owed")

    return _run(request, f"{P}/invoices/{number}", go)


@router.post(P + "/payments/{payment_id}/void")
def void_payment(request: Request, payment_id: UUID, reason: Annotated[str, Form()] = "", db: Session = Depends(get_db), _: User = Depends(actor("mfg.approve"))):
    def go() -> str:
        payment, row = purchasing.void_payment(db, payment_id, reason)
        return f"Payment of ${payment.amount:,.2f} voided|{P}/invoices/{row.number}"

    return _run(request, f"{P}/invoices", go)


# ---------------------------------------------------------------- spending


@router.get(P + "/spend")
def spend_page(request: Request, start: str = "", end: str = "", db: Session = Depends(get_db), user: User = Depends(reader)):
    from app.mfg.money import costs_by_category

    today = terms.shop_date()
    try:
        a, b = date.fromisoformat(start) if start else date(today.year - 1, today.month, 1), date.fromisoformat(end) if end else today
    except ValueError:
        a, b = date(today.year - 1, today.month, 1), today
    names, by_vendor, by_month = _names(db), {}, {}
    for r in db.scalars(select(MfgVendorInvoice).where(MfgVendorInvoice.status != "void", MfgVendorInvoice.invoice_date >= a, MfgVendorInvoice.invoice_date <= b)).all():
        n, v = by_vendor.get(r.supplier_id, (0, ZERO))
        by_vendor[r.supplier_id] = (n + 1, v + r.total)
        key = r.invoice_date.replace(day=1)
        by_month[key] = by_month.get(key, ZERO) + r.total
    total = sum((v for _, v in by_vendor.values()), ZERO)
    share = lambda v: f"{v / total * 100:.0f}%" if total else ""  # noqa: E731
    return _page(request, "purchase_spend", "spend", "Spending", user, START=a.isoformat(), END=b.isoformat(), TOTAL=money(total),
                 BY_VENDOR=[(str(k), names.get(k, ""), n, money(v), share(v)) for k, (n, v) in sorted(by_vendor.items(), key=lambda kv: -kv[1][1])],
                 BY_CATEGORY=[(k, money(v), share(v)) for k, v in costs_by_category(db, a, b, loans=True)],
                 BY_MONTH=[(f"{k:%B %Y}", money(v)) for k, v in sorted(by_month.items(), reverse=True)])


@router.get(P + "/receiving")
def receiving(request: Request):
    from fastapi.responses import RedirectResponse

    return RedirectResponse(P, status_code=303)

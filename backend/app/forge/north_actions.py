"""Write flows for the North staff UI.

Plain HTML form posts, authenticated by the staff session (or a bearer token), that call the same
services as the /api/mfg routes. Each action checks the same permission its API route checks,
refuses cross-site posts, and redirects back with a one-line result message (post/redirect/get).
No action invents data: every value comes from the form or from the record being changed.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Callable
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import oauth2_scheme
from app.forge.router import _staff
from app.mfg.business_models import MfgCustomer
from app.mfg.sales_models import MfgInvoice, MfgQuote, MfgSalesOrder, MfgSalesOrderLine
from app.mfg.work_order_models import MfgWorkOrder
from app.models import User

router = APIRouter(prefix="/forge/actions", include_in_schema=False)

FLASH_KEY = "north_flash"


def _same_origin(request: Request) -> None:
    """Session cookies are SameSite=Lax; this also rejects a post whose Origin/Referer is another site."""
    source = request.headers.get("origin") or request.headers.get("referer")
    if not source:
        return
    host = urlsplit(source).netloc
    if host and host != request.headers.get("host", request.url.netloc):
        raise HTTPException(status_code=403, detail="Cross-site form post refused")


def actor(code: str) -> Callable:
    def _dep(
        request: Request,
        db: Annotated[Session, Depends(get_db)],
        token: Annotated[str | None, Depends(oauth2_scheme)],
    ) -> User:
        _same_origin(request)
        return _staff(db, request, token, code)

    return _dep


def _flash(request: Request, kind: str, message: str, link: str | None = None) -> None:
    request.session[FLASH_KEY] = [kind, message[:300]] + ([link] if link else [])


def _back(request: Request, url: str, message: str, kind: str = "ok") -> RedirectResponse:
    _flash(request, kind, message)
    return RedirectResponse(_local(url), status_code=303)


def _local(url: str) -> str:
    """Only redirect within Forge."""
    return url if url.startswith("/forge") and not url.startswith("//") else "/forge"


def _run(request: Request, url: str, fn: Callable[[], str], ok_url: Callable[[str], str] | None = None) -> RedirectResponse:
    """Run a service call. Its domain errors become a red message on the page the form came from."""
    from app.mfg.customer_accounts import CustomerError
    from app.mfg.equipment import EquipmentError
    from app.mfg.equipment_media import EquipmentMediaError
    from app.mfg.inventory import InventoryError
    from app.mfg.products import ProductError
    from app.mfg.reports import ReportError
    from app.mfg.sales import SalesError
    from app.mfg.work_orders import WorkOrderError

    try:
        result = fn()
    except (SalesError, WorkOrderError, ProductError, InventoryError, EquipmentError, ReportError, CustomerError, EquipmentMediaError) as exc:
        return _back(request, url, str(exc), "err")
    except (ValueError, ArithmeticError) as exc:
        return _back(request, url, f"Check the values entered ({exc})", "err")
    message, _, target = result.partition("|")
    return _back(request, target or url, message)


def _uuid(value: str | None) -> UUID | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return UUID(value)
    except ValueError as exc:
        raise ValueError("unknown record") from exc


def _opt(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


# ---------------------------------------------------------------- customers


def _customer_form(
    name: str, kind: str, notes: str, contact_name: str, email: str, phone: str,
    address: str, city: str, region: str, postal_code: str, country: str, active: str, payment_terms: str,
) -> dict:
    return {
        "name": name, "kind": kind, "notes": notes, "contact_name": contact_name, "email": email, "phone": phone,
        "address": address, "city": city, "region": region, "postal_code": postal_code, "country": country,
        "active": bool(active), "payment_terms": payment_terms,
    }


@router.post("/customers")
def create_customer(
    request: Request,
    name: Annotated[str, Form()],
    kind: Annotated[str, Form()] = "business",
    notes: Annotated[str, Form()] = "",
    contact_name: Annotated[str, Form()] = "",
    email: Annotated[str, Form()] = "",
    phone: Annotated[str, Form()] = "",
    address: Annotated[str, Form()] = "",
    city: Annotated[str, Form()] = "",
    region: Annotated[str, Form()] = "",
    postal_code: Annotated[str, Form()] = "",
    country: Annotated[str, Form()] = "",
    active: Annotated[str, Form()] = "",
    payment_terms: Annotated[str, Form()] = "",
    sign_in: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "/forge/customers",
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.sales")),
):
    from app.mfg.customer_accounts import CustomerError, save_customer

    form = _customer_form(name, kind, notes, contact_name, email, phone, address, city, region, postal_code, country, active, payment_terms)
    try:
        row = save_customer(db, None, form)
    except CustomerError as exc:
        return _back(request, back, str(exc), "err")
    url = f"/forge/customers/{row.id}"
    if sign_in:
        return _sign_in(request, db, user, row.id, True, url, prefix=f"Customer {row.name} added. ")
    return _back(request, url, f"Customer {row.name} added")


@router.post("/customers/{customer_id}")
def update_customer(
    request: Request,
    customer_id: UUID,
    name: Annotated[str, Form()],
    kind: Annotated[str, Form()] = "business",
    notes: Annotated[str, Form()] = "",
    contact_name: Annotated[str, Form()] = "",
    email: Annotated[str, Form()] = "",
    phone: Annotated[str, Form()] = "",
    address: Annotated[str, Form()] = "",
    city: Annotated[str, Form()] = "",
    region: Annotated[str, Form()] = "",
    postal_code: Annotated[str, Form()] = "",
    country: Annotated[str, Form()] = "",
    active: Annotated[str, Form()] = "",
    payment_terms: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.customer_accounts import save_customer

    form = _customer_form(name, kind, notes, contact_name, email, phone, address, city, region, postal_code, country, active, payment_terms)

    def go() -> str:
        row = save_customer(db, customer_id, form)
        return f"Saved {row.name}" + ("" if row.active else " (inactive)")

    return _run(request, f"/forge/customers/{customer_id}", go)


def _sign_in(request: Request, db: Session, user: User, customer_id, enabled: bool, url: str, prefix: str = "") -> RedirectResponse:
    """Customer logins are accounts: only Forge admins may create or link them."""
    from app.mfg.deps import permission_codes, user_can
    from app.mfg.customer_accounts import CustomerError, set_sign_in

    if not user_can(permission_codes(db, user.id), "mfg.admin"):
        return _back(request, url, prefix + "Only a Forge admin can turn customer sign-in on or off.", "err")
    host = request.headers.get("host", "")
    site = f"https://{host[len('forge.'):]}" if host.startswith("forge.") else None
    try:
        result = set_sign_in(db, customer_id, enabled, site)
    except CustomerError as exc:
        return _back(request, url, prefix + str(exc), "err")
    _flash(request, "ok", prefix + result.message, result.link)
    return RedirectResponse(_local(url), status_code=303)


@router.post("/customers/{customer_id}/sign-in")
def customer_sign_in(
    request: Request,
    customer_id: UUID,
    enabled: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.sales")),
):
    return _sign_in(request, db, user, customer_id, bool(enabled), f"/forge/customers/{customer_id}")


@router.post("/customers/{customer_id}/prices")
def save_customer_price(
    request: Request,
    customer_id: UUID,
    unit_price: Annotated[str, Form()],
    item: Annotated[str, Form()] = "",
    unit: Annotated[str, Form()] = "each",
    product_id: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.sales")),
):
    from app.mfg.customer_prices import save

    def go() -> str:
        row = save(db, customer_id, item=item, unit_price=unit_price, unit=unit, product_id=_uuid(product_id), user_id=user.id)
        return f"{row.item} is ${row.unit_price:,.2f} for this customer. New quotes fill it in; existing ones don't change"

    return _run(request, f"/forge/customers/{customer_id}#prices", go)


@router.post("/customers/{customer_id}/prices/{price_id}/remove")
def remove_customer_price(
    request: Request,
    customer_id: UUID,
    price_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.customer_prices import remove

    return _run(request, f"/forge/customers/{customer_id}#prices", lambda: f"Special price for {remove(db, customer_id, price_id)} removed")


@router.post("/settings/customer-portal")
def customer_portal_switch(
    request: Request,
    enabled: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "/forge/customers",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.admin")),
):
    from app.mfg.customer_accounts import set_portal_enabled

    set_portal_enabled(db, bool(enabled))
    state = "on" if enabled else "off"
    return _back(request, back, f"Customer account pages on hoodooak.com are now {state}")


# ---------------------------------------------------------------- quotes


@router.post("/quotes")
def create_quote(
    request: Request,
    customer_id: Annotated[str, Form()],
    expires_on: Annotated[str, Form()] = "",
    jurisdiction: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "/forge/financials/quotes",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.sales import create_quote as svc

    def go() -> str:
        row = svc(
            db,
            {
                "customer_id": _uuid(customer_id),
                "expires_on": date.fromisoformat(expires_on) if expires_on else None,
                "jurisdiction": _opt(jurisdiction),
                "notes": _opt(notes),
            },
        )
        return f"Quote {row.number} created. Add its lines below.|/forge/financials/quotes/{row.number}"

    return _run(request, back, go)


def _quote(db: Session, number: str) -> MfgQuote:
    row = db.scalar(select(MfgQuote).where(MfgQuote.number == number))
    if row is None:
        raise HTTPException(status_code=404, detail="Quote not found")
    return row


@router.post("/quotes/{number}/lines")
def add_quote_line(
    request: Request,
    number: str,
    description: Annotated[str, Form()],
    quantity: Annotated[str, Form()],
    unit_price: Annotated[str, Form()] = "",  # blank: the customer's special price
    kind: Annotated[str, Form()] = "custom",
    product_id: Annotated[str, Form()] = "",
    taxable: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.sales import add_quote_line as svc

    quote = _quote(db, number)
    url = f"/forge/financials/quotes/{number}"

    def go() -> str:
        svc(
            db,
            quote.id,
            {
                "kind": kind,
                "description": description.strip(),
                "quantity": quantity,
                "unit_price": unit_price,
                "taxable": bool(taxable),
                "product_id": _uuid(product_id),
            },
        )
        return "Line added"

    return _run(request, url, go)


@router.post("/quotes/{number}/status")
def set_quote_status(
    request: Request,
    number: str,
    status: Annotated[str, Form()],
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.sales import set_quote_status as svc

    quote = _quote(db, number)

    def go() -> str:
        row = svc(db, quote.id, status)
        return f"Quote marked {row.status}"

    return _run(request, f"/forge/financials/quotes/{number}", go)


@router.post("/quotes/{number}/convert")
def convert_quote(
    request: Request,
    number: str,
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.sales")),
):
    from app.mfg.sales import convert_quote as svc

    quote = _quote(db, number)

    def go() -> str:
        order = svc(db, quote.id, user.id)
        return f"Sales order {order.number} created from {number}|/forge/orders/{order.number}"

    return _run(request, f"/forge/financials/quotes/{number}", go)


@router.post("/orders/{number}/status")
def set_order_status(
    request: Request,
    number: str,
    status: Annotated[str, Form()],
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.order_status import ORDER_STATUSES
    from app.mfg.sales import set_order_status as svc

    def go() -> str:
        order = svc(db, number, status)
        return f"{order.number} is now {ORDER_STATUSES[order.status]}"

    return _run(request, f"/forge/orders/{number}", go)


@router.post("/orders/{number}/fulfillment")
def set_order_fulfillment(
    request: Request,
    number: str,
    fulfillment: Annotated[str, Form()],
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.sales import ORDER_FULFILLMENTS, set_order_fulfillment as svc

    def go() -> str:
        order = svc(db, number, fulfillment)
        return f"{order.number} fulfillment set to {ORDER_FULFILLMENTS[order.fulfillment]}"

    return _run(request, f"/forge/orders/{number}", go)


# ---------------------------------------------------------------- invoices and payments


@router.post("/invoices")
def create_invoice(
    request: Request,
    sales_order: Annotated[str, Form()] = "",
    kind: Annotated[str, Form()] = "standard",
    amount: Annotated[str, Form()] = "",
    shipping_amount: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "/forge/financials/invoices",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    """Standard invoice: every not-yet-invoiced quantity on the order. Deposit: the amount entered."""
    from decimal import Decimal

    from app.mfg.sales import create_invoice as svc

    def go() -> str:
        order = db.scalar(select(MfgSalesOrder).where(MfgSalesOrder.number == sales_order.strip()))
        if order is None:
            raise ValueError("pick a sales order")
        lines = []
        if kind != "deposit":
            for line in db.scalars(select(MfgSalesOrderLine).where(MfgSalesOrderLine.sales_order_id == order.id)).all():
                remaining = Decimal(line.quantity) - Decimal(line.qty_invoiced or 0)
                if remaining > 0:
                    lines.append({"sales_order_line_id": line.id, "quantity": str(remaining)})
            if not lines:
                return f"Everything on {order.number} is already invoiced"
        row = svc(
            db,
            {
                "sales_order_id": order.id,
                "kind": kind,
                "amount": _opt(amount),
                "shipping_amount": _opt(shipping_amount),
                "lines": lines,
                "notes": _opt(notes),
            },
        )
        return f"Draft invoice {row.number} created|/forge/financials/invoices/{row.number}"

    return _run(request, back, go)


def _invoice(db: Session, number: str) -> MfgInvoice:
    row = db.scalar(select(MfgInvoice).where(MfgInvoice.number == number))
    if row is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return row


@router.get("/invoices/{number}/pdf")
def invoice_pdf(number: str, db: Session = Depends(get_db), _: User = Depends(actor("mfg.sales"))):
    from fastapi.responses import Response

    from app.mfg.sales import SalesError, invoice_pdf as svc

    inv = _invoice(db, number)
    try:
        payload = svc(db, inv.id)
    except SalesError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return Response(content=payload, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{number}.pdf"'})


@router.post("/invoices/{number}/terms")
def set_invoice_terms(
    request: Request,
    number: str,
    payment_terms: Annotated[str, Form()],
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.sales")),
):
    from app.mfg.sales import set_invoice_terms as svc
    from app.mfg.terms import label

    inv = _invoice(db, number)

    def go() -> str:
        svc(db, inv.id, payment_terms)
        return f"Invoice {number} terms set to {label(payment_terms)}"

    return _run(request, f"/forge/financials/invoices/{number}", go)


@router.post("/invoices/{number}/issue")
def issue_invoice(request: Request, number: str, db: Session = Depends(get_db), _: User = Depends(actor("mfg.sales"))):
    from app.mfg.sales import issue_invoice as svc

    inv = _invoice(db, number)

    def go() -> str:
        svc(db, inv.id)
        return f"Invoice {number} issued"

    return _run(request, f"/forge/financials/invoices/{number}", go)


@router.post("/invoices/{number}/send")
def send_invoice(request: Request, number: str, db: Session = Depends(get_db), _: User = Depends(actor("mfg.sales"))):
    """Approve & Email: issues a draft (due date from its payment terms) and emails the PDF to the customer. On an issued invoice it emails it again."""
    from app.mfg.invoice_doc import email_invoice
    from app.mfg.sales import issue_invoice as issue

    inv = _invoice(db, number)
    url = f"/forge/financials/invoices/{number}"

    def go() -> str:
        if inv.status == "void":
            raise ValueError("a void invoice can't be sent")
        was_draft = inv.status == "draft"
        if was_draft:
            issue(db, inv.id)
        ok, info = email_invoice(db, inv)
        done = f"Invoice {number} approved and issued. " if was_draft else ""
        if ok:
            return f"{done}Emailed to {info}"
        return f"{done}Email NOT sent: {info}"

    return _run(request, url, go)


@router.post("/invoices/{number}/void")
def void_invoice(request: Request, number: str, db: Session = Depends(get_db), _: User = Depends(actor("mfg.approve"))):
    from app.mfg.sales import void_invoice as svc

    inv = _invoice(db, number)

    def go() -> str:
        svc(db, inv.id)
        return f"Invoice {number} voided"

    return _run(request, f"/forge/financials/invoices/{number}", go)


@router.post("/payments")
def record_payment(
    request: Request,
    customer_id: Annotated[str, Form()],
    method: Annotated[str, Form()],
    amount: Annotated[str, Form()],
    invoice: Annotated[str, Form()] = "",
    reference: Annotated[str, Form()] = "",
    received_on: Annotated[str, Form()] = "",
    card_brand: Annotated[str, Form()] = "",
    card_last4: Annotated[str, Form()] = "",
    bank_name: Annotated[str, Form()] = "",
    tendered: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "/forge/financials/payments",
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.sales")),
):
    """Records a payment already received (cash, check, card taken elsewhere...). No card details are taken."""
    from decimal import Decimal

    from app.mfg.sales import METHOD_LABELS, record_payment as svc

    def go() -> str:
        change = ""
        memo = note.strip()
        if method == "cash" and tendered.strip():
            given = Decimal(tendered) - Decimal(amount)
            if given < 0:
                raise ValueError("cash given is less than the amount")
            change = f". Change due ${given:,.2f}"
            memo = f"{memo} Cash given ${Decimal(tendered):,.2f}, change ${given:,.2f}".strip()
        inv = _invoice(db, invoice.strip()) if invoice.strip() else None
        cust = _uuid(customer_id) or (inv.customer_id if inv else None)
        if cust is None:
            raise ValueError("pick a customer")
        svc(
            db,
            {
                "customer_id": cust,
                "method": method,
                "amount": amount,
                "invoice_id": inv.id if inv else None,
                "external_reference": _opt(reference),
                "received_on": date.fromisoformat(received_on) if received_on else None,
                "card_brand": card_brand,
                "card_last4": card_last4,
                "bank_name": bank_name,
                "note": memo,
                "need_check_number": True,
                "recorded_by": user.id,
            },
        )
        where = f" and applied to {inv.number}" if inv else ""
        return f"{METHOD_LABELS[method]} payment of ${Decimal(amount):,.2f} recorded{where}{change}"

    return _run(request, back, go)


@router.post("/payments/{payment_id}/void")
def void_payment(
    request: Request,
    payment_id: UUID,
    reason: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "/forge/financials/payments",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.approve")),
):
    from app.mfg.sales import void_payment as svc

    def go() -> str:
        row = svc(db, payment_id, reason)
        return f"Payment of ${row.amount:,.2f} voided"

    return _run(request, back, go)


@router.get("/accounting-export")
def accounting_export(start: str, end: str, part: str = "", side: str = "", db: Session = Depends(get_db), _: User = Depends(actor("mfg.sales"))):
    """Both divisions' invoices and payments (or one's) for the accountant: a zip of CSV files, or one CSV."""
    from fastapi.responses import Response

    from app.mfg.accounting_export import PARTS, as_zip, build

    who = {"forge": "hoodoo", "loft": "parachute-loft"}.get(side, "hhio")
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if part == "quickbooks":
            from app.mfg import quickbooks_export as qb

            return Response(qb.as_zip(qb.build(db, first, last, side)), media_type="application/zip",
                            headers={"Content-Disposition": f'attachment; filename="{who}-quickbooks-{start}-to-{end}.zip"'})
        files = build(db, first, last, side)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Check the dates ({exc})") from exc
    name = f"{who}-{part or 'accounting'}-{start}-to-{end}"
    if not part:
        return Response(as_zip(files), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})
    if part not in PARTS:
        raise HTTPException(status_code=404, detail="Not found")
    return Response("\ufeff" + files[part], media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


# ---------------------------------------------------------------- products


@router.post("/products")
def create_product(
    request: Request,
    code: Annotated[str, Form()],
    name: Annotated[str, Form()],
    category_id: Annotated[str, Form()],
    product_type: Annotated[str, Form()],
    fulfillment_type: Annotated[str, Form()],
    description: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.products")),
):
    from app.mfg.products import create_product as svc

    def go() -> str:
        row = svc(
            db,
            {
                "code": code.strip(),
                "name": name.strip(),
                "category_id": _uuid(category_id),
                "product_type": product_type,
                "fulfillment_type": fulfillment_type,
                "description": _opt(description),
            },
            user.id,
        )
        return f"Product {row.code} created|/forge/products/{row.code}"

    return _run(request, "/forge/products", go)


# ---------------------------------------------------------------- production


def _wo(db: Session, number: str) -> MfgWorkOrder:
    row = db.scalar(select(MfgWorkOrder).where(MfgWorkOrder.number == number))
    if row is None:
        raise HTTPException(status_code=404, detail="Work order not found")
    return row


@router.post("/work-orders")
def create_work_order(
    request: Request,
    product_id: Annotated[str, Form()],
    quantity: Annotated[str, Form()],
    origin: Annotated[str, Form()] = "replenishment",
    customer_id: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "/forge/production",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.production")),
):
    from app.mfg.work_orders import create_order

    def go() -> str:
        row = create_order(
            db,
            {"product_id": _uuid(product_id), "origin": origin, "quantity": quantity, "customer_id": _uuid(customer_id)},
        )
        return f"Work order {row.number} created as {row.status}|/forge/production/work-orders/{row.number}"

    return _run(request, back, go)


@router.post("/work-orders/{number}/status")
def set_work_order_status(
    request: Request,
    number: str,
    status: Annotated[str, Form()],
    reason: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.production")),
):
    from app.mfg.work_orders import set_status

    wo = _wo(db, number)

    def go() -> str:
        row = set_status(db, wo.id, status, _opt(reason))
        return f"{number} is now {row.status.replace('_', ' ')}"

    return _run(request, back or f"/forge/production/work-orders/{number}", go)


@router.post("/work-orders/{number}/inspect")
def inspect_work_order(
    request: Request,
    number: str,
    result: Annotated[str, Form()],
    quantity: Annotated[str, Form()] = "0",
    name: Annotated[str, Form()] = "Final",
    tolerance: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.production")),
):
    from app.mfg.work_orders import inspect

    wo = _wo(db, number)

    def go() -> str:
        inspect(db, wo.id, {"result": result, "quantity": quantity, "name": name, "tolerance": _opt(tolerance)})
        if result == "fail":
            return f"Failed inspection recorded on {number}; {quantity} unit(s) logged as a defect"
        return f"Passed inspection recorded on {number}"

    return _run(request, back or f"/forge/quality/inspections/{number}", go)


@router.post("/nonconformances/{nc_id}")
def set_disposition(
    request: Request,
    nc_id: UUID,
    disposition: Annotated[str, Form()],
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.production")),
):
    from app.mfg.work_orders import set_nonconformance_disposition

    def go() -> str:
        row = set_nonconformance_disposition(db, nc_id, disposition)
        return f"Defect marked {row.disposition.replace('_', ' ')}"

    return _run(request, "/forge/quality/defects", go)


# ---------------------------------------------------------------- equipment


@router.post("/equipment/{code}/maintenance")
def log_maintenance(
    request: Request,
    code: str,
    notes: Annotated[str, Form()] = "",
    provider: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.equipment")),
):
    from app.mfg.equipment import record_maintenance
    from app.mfg.equipment_models import MfgEquipment

    eq = db.scalar(select(MfgEquipment).where(MfgEquipment.code == code))
    if eq is None:
        raise HTTPException(status_code=404, detail="Equipment not found")

    def go() -> str:
        record_maintenance(db, eq.id, {"notes": _opt(notes), "provider": _opt(provider)})
        return f"Maintenance logged for {eq.code}"

    return _run(request, f"/forge/equipment/{code}/history", go)


@router.post("/maintenance-schedules")
def add_maintenance_schedule(
    request: Request,
    equipment: Annotated[str, Form()],
    name: Annotated[str, Form()],
    interval_days: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.equipment")),
):
    from app.mfg.equipment import add_schedule
    from app.mfg.equipment_models import MfgEquipment

    eq = db.scalar(select(MfgEquipment).where(MfgEquipment.code == equipment))
    if eq is None:
        return _back(request, "/forge/equipment/maintenance", "Pick a machine", "err")

    def go() -> str:
        add_schedule(db, eq.id, {"name": name.strip(), "interval_days": int(interval_days) if interval_days.strip() else None})
        return f"Maintenance schedule added for {eq.code}"

    return _run(request, "/forge/equipment/maintenance", go)


def _equipment_form(**kw) -> dict:
    return kw


@router.post("/equipment")
def create_equipment_action(
    request: Request,
    code: Annotated[str, Form()],
    name: Annotated[str, Form()],
    category: Annotated[str, Form()],
    status: Annotated[str, Form()] = "unknown",
    manufacturer: Annotated[str, Form()] = "",
    model: Annotated[str, Form()] = "",
    serial_number: Annotated[str, Form()] = "",
    department: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    machine_type: Annotated[str, Form()] = "",
    needles: Annotated[str, Form()] = "",
    gauge: Annotated[str, Form()] = "",
    needle_size: Annotated[str, Form()] = "",
    thread_size: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.equipment")),
):
    from app.mfg.equipment_media import save_equipment

    data = _equipment_form(code=code, name=name, category=category, status=status, manufacturer=manufacturer, model=model,
                           serial_number=serial_number, department=department, notes=notes, machine_type=machine_type,
                           needles=needles, gauge=gauge, needle_size=needle_size, thread_size=thread_size)

    def go() -> str:
        eq = save_equipment(db, None, data)
        return f"{eq.code} {eq.name} added. Add photos and manuals below.|/forge/equipment/{eq.code}"

    return _run(request, "/forge/equipment", go)


@router.post("/equipment/{code}/details")
def update_equipment_action(
    request: Request,
    code: str,
    name: Annotated[str, Form()],
    category: Annotated[str, Form()],
    status: Annotated[str, Form()] = "unknown",
    manufacturer: Annotated[str, Form()] = "",
    model: Annotated[str, Form()] = "",
    serial_number: Annotated[str, Form()] = "",
    department: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    machine_type: Annotated[str, Form()] = "",
    needles: Annotated[str, Form()] = "",
    gauge: Annotated[str, Form()] = "",
    needle_size: Annotated[str, Form()] = "",
    thread_size: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.equipment")),
):
    from app.mfg.equipment_media import save_equipment

    data = _equipment_form(name=name, category=category, status=status, manufacturer=manufacturer, model=model,
                           serial_number=serial_number, department=department, notes=notes, machine_type=machine_type,
                           needles=needles, gauge=gauge, needle_size=needle_size, thread_size=thread_size)

    def go() -> str:
        eq = save_equipment(db, code, data)
        return f"Saved {eq.name}"

    return _run(request, f"/forge/equipment/{code}", go)


@router.post("/equipment/{code}/media")
async def upload_equipment_media(
    request: Request,
    code: str,
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.equipment")),
):
    from app.mfg.equipment_media import EquipmentMediaError, save_media
    from app.mfg.equipment_models import MfgEquipment

    eq = db.scalar(select(MfgEquipment).where(MfgEquipment.code == code))
    if eq is None:
        raise HTTPException(status_code=404, detail="Equipment not found")
    form = await request.form()
    files = [f for f in form.getlist("files") if getattr(f, "filename", "")]
    if not files:
        return _back(request, f"/forge/equipment/{code}", "Choose at least one photo or PDF", "err")
    saved, errors = [], []
    for f in files:
        try:
            saved.append(save_media(eq, f.filename, await f.read()))
        except EquipmentMediaError as exc:
            errors.append(str(exc))
    if errors:
        return _back(request, f"/forge/equipment/{code}", f"Added {len(saved)}. " + "; ".join(errors), "err")
    return _back(request, f"/forge/equipment/{code}", f"Added {len(saved)} file(s)")


@router.post("/equipment/{code}/media/delete")
def delete_equipment_media(
    request: Request,
    code: str,
    name: Annotated[str, Form()],
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.equipment")),
):
    from app.mfg.equipment_media import delete_media
    from app.mfg.equipment_models import MfgEquipment

    eq = db.scalar(select(MfgEquipment).where(MfgEquipment.code == code))
    if eq is None:
        raise HTTPException(status_code=404, detail="Equipment not found")

    def go() -> str:
        delete_media(eq, name)
        return f"Removed {name}"

    return _run(request, f"/forge/equipment/{code}", go)


# ---------------------------------------------------------------- reports


@router.post("/reports/saved")
def save_report(
    request: Request,
    name: Annotated[str, Form()],
    start: Annotated[str, Form()],
    end: Annotated[str, Form()],
    customer_id: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    _: User = Depends(actor("mfg.costs")),
):
    from app.mfg.reports import save_report as svc

    def go() -> str:
        date.fromisoformat(start)
        date.fromisoformat(end)
        if not name.strip():
            raise ValueError("name the report")
        filters = {"report": "sales", "start": start, "end": end}
        if customer_id.strip():
            filters["customer_id"] = str(_uuid(customer_id))
        svc(db, name.strip(), filters)
        return f"Saved report {name.strip()}|/forge/reports/library"

    return _run(request, "/forge/reports/builder", go)


def customers_for_forms(db: Session) -> list[tuple[str, str]]:
    return [(str(r.id), r.name) for r in db.scalars(select(MfgCustomer).order_by(MfgCustomer.name)).all()]


# ---------------------------------------------------------------- store listing (hoodooak.com)


@router.post("/products/{code}/edit")
def edit_product(
    code: str,
    request: Request,
    name: Annotated[str, Form()],
    category_id: Annotated[str, Form()],
    status: Annotated[str, Form()],
    manufacturing_status: Annotated[str, Form()],
    product_type: Annotated[str, Form()],
    fulfillment_type: Annotated[str, Form()],
    description: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.products")),
):
    from app.forge.north_live import product_by_code
    from app.mfg.products import ProductError, update_product

    product = product_by_code(db, code)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    url = f"/forge/products/{product.code}"

    def go() -> str:
        if len(name.strip()) > 200:
            raise ProductError("Keep the product name under 200 characters")
        form = {
            "name": name.strip(),
            "category_id": _uuid(category_id),
            "status": status,
            "manufacturing_status": manufacturing_status,
            "product_type": product_type,
            "fulfillment_type": fulfillment_type,
            # Browsers post line breaks as CRLF.
            "description": _opt(description.replace("\r\n", "\n")),
            "notes": _opt(notes.replace("\r\n", "\n")),
        }
        # Only what changed goes to the service, so the product history names the real edits.
        changed = {k: v for k, v in form.items() if v != (getattr(product, k) or None)}
        if not changed:
            return f"Nothing was changed.|{url}"
        update_product(db, product.id, changed, user.id)
        return f"{product.code} saved.|{url}"

    return _run(request, f"{url}/edit", go)


@router.post("/products/{code}/stage")
def set_product_stage(
    code: str,
    request: Request,
    stage: Annotated[str, Form()],
    db: Session = Depends(get_db),
    user: User = Depends(actor("mfg.products")),
):
    from app.forge.north_live import product_by_code
    from app.mfg.products import set_organization_stage

    product = product_by_code(db, code)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    def go() -> str:
        row = set_organization_stage(db, product.id, stage, None, user.id)
        if row.organization_stage == "in_work":
            return f"{row.code} is now In Work. It's hidden from the normal product list."
        return f"{row.code} is now {(row.organization_stage or '').title()}. It shows in the product list."

    return _run(request, f"/forge/products/{product.code}", go)


@router.post("/products/{code}/store")
async def save_store_listing(code: str, request: Request, db: Session = Depends(get_db), user: User = Depends(actor("mfg.products"))):
    from app.forge.north_live import product_by_code
    from app.storefront import StorePricingError, save_listing

    product = product_by_code(db, code)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    form = dict(await request.form())
    url = f"/forge/products/{product.code}"
    try:
        msg = save_listing(db, product, form, user.id)
    except StorePricingError as e:
        db.rollback()
        return _back(request, url, str(e), "err")
    return _back(request, url, msg)


@router.post("/pricing")
async def save_pricing(request: Request, db: Session = Depends(get_db), user: User = Depends(actor("mfg.products"))):
    from app.storefront_pricing import PricingError, apply_form

    form = dict(await request.form())
    try:
        warn = apply_form(db, form, user.id)
    except PricingError as e:
        db.rollback()
        return _back(request, "/forge/pricing", str(e), "err")
    msg = "Pricing saved. The store shows the new prices now."
    if warn:
        msg += f" {len(warn)} price check{'s' if len(warn) != 1 else ''} to review below."
    return _back(request, "/forge/pricing", msg)


# ---------------------------------------------------------------- settings


@router.post("/settings/storefront")
async def save_storefront_mode(request: Request, db: Session = Depends(get_db), user: User = Depends(actor("mfg.products"))):
    from app import storefront_mode

    form = await request.form()
    on = form.get("maintenance") in ("on", "true", "1")
    storefront_mode.save(db, on, str(form.get("message") or ""), user.id)
    msg = ("Maintenance mode is on. The public sees the opening-soon page; signed-in staff see the store."
           if on else "Maintenance mode is off. hoodooak.com is open to the public.")
    return _back(request, "/forge/settings", msg)

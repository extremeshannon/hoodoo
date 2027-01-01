"""The buying side: vendors, purchase orders, vendor invoices and payments to vendors.

Vendors are the mfg_suppliers rows materials and thread already point at. Purchase orders and stock receipts are the
inventory module's; this adds what staff need around them (edit a draft, lines that aren't stock, place, receive, close)
and what comes after: the vendor's invoice and paying it. Nothing is emailed from here: see po_doc.py.
"""
from __future__ import annotations

import re
import shutil
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.mfg import inventory, terms
from app.mfg.business_models import MfgInventoryItem, MfgPurchaseOrder, MfgPurchaseOrderLine
from app.mfg.inventory import InventoryError
from app.mfg.models import MfgStorageLocation, MfgSupplier, MfgUnit
from app.mfg.numbering import next_number
from app.mfg.purchasing_models import MfgVendorInvoice, MfgVendorPayment

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
CATEGORIES = {
    "materials": "Materials & Fabric",
    "hardware": "Hardware & Trims",
    "thread": "Thread & Embroidery",
    "resale": "Goods for Resale",
    "equipment": "Machines & Equipment",
    "tools": "Tools & Shop Supplies",
    "services": "Outside Services",
    "shipping": "Shipping & Freight",
    "office": "Office & Software",
    "facility": "Rent & Utilities",
    "marketing": "Advertising & Marketing",
    "loans": "Loan Payments",
    "other": "Other",
}
NOT_COSTS = ("loans",)  # money paid out, but paying back a loan is not a cost, so it stays out of costs and profit
PO_STATUS = {
    "draft": "Draft", "awaiting_approval": "Draft", "approved": "Draft", "ordered": "Ordered", "partially_received": "Partly Received",
    "received": "Received", "closed": "Closed", "cancelled": "Cancelled",
}
OPEN_PO = ("ordered", "partially_received")
SHIP_TO = "Hoodoo\n7362 W Parks Hwy PMB 213\nWasilla, AK 99623"
FILE_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
MAX_FILE = 25 * 1024 * 1024


class PurchasingError(InventoryError):
    """Shown to staff as it is."""


def cents(value, name: str = "Amount") -> Decimal:
    if value is None or str(value).strip() == "":
        return ZERO
    try:
        number = Decimal(str(value).replace(",", "").replace("$", "").strip())
    except ArithmeticError as exc:
        raise PurchasingError(f"{name} is not a number") from exc
    if not number.is_finite() or abs(number) >= Decimal("10000000000"):
        raise PurchasingError(f"{name} is not a number")
    if number < 0:
        raise PurchasingError(f"{name} can't be negative")
    return number.quantize(CENT, rounding=ROUND_HALF_UP)


def _text(value, size: int | None = None) -> str | None:
    value = (value or "").strip()
    return (value[:size] if size else value) or None


def _division(value) -> str:
    from app.mfg.books import DIVISIONS

    if value not in DIVISIONS:
        raise PurchasingError("Pick the division from the list")
    return value


# ---------------------------------------------------------------- vendors


def save_vendor(db: Session, vendor_id, data: dict) -> MfgSupplier:
    """Create (vendor_id None) or update a vendor."""
    name = " ".join((data.get("name") or "").split())[:255]
    if not name:
        raise PurchasingError("A vendor needs a name")
    email = _text(data.get("email"), 320)
    if email and not re.fullmatch(r"[^\s@,;<>\"]+@[^\s@,;<>\"]+\.[^\s@,;<>\"]+", email):
        raise PurchasingError("That email address doesn't look right. Enter one address")
    if (data.get("payment_terms") or terms.DEFAULT) not in terms.TERMS:
        raise PurchasingError("Payment terms are not on the list")
    if data.get("category") and data["category"] not in CATEGORIES:
        raise PurchasingError("Pick the category from the list")
    website = _text(data.get("website"), 255)
    if website and not re.match(r"https?://", website, re.I):
        website = f"https://{website}"[:255]
    same = select(MfgSupplier).where(func.lower(MfgSupplier.name) == name.lower())
    if vendor_id is not None:
        same = same.where(MfgSupplier.id != vendor_id)
    if db.scalar(same) is not None:
        raise PurchasingError(f"{name} is already a vendor")
    if vendor_id is None:
        base = re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")[:40] or "VENDOR"
        code, n = base, 1
        while db.scalar(select(MfgSupplier.id).where(MfgSupplier.code == code)):
            n += 1
            code = f"{base}-{n}"
        row = MfgSupplier(code=code, name=name)
        db.add(row)
    else:
        row = vendor(db, vendor_id)
        row.active = bool(data.get("active"))
    row.name = name
    row.contact_name = _text(data.get("contact_name"), 255)
    row.email = email
    row.phone = _text(data.get("phone"), 40)
    row.address = _text(data.get("address"))
    row.account_number = _text(data.get("account_number"), 80)
    row.website = website
    row.payment_terms = data.get("payment_terms") or terms.DEFAULT
    row.category = data.get("category") or None
    row.division = _division(data.get("division") or row.division or "forge")
    row.notes = _text(data.get("notes"))
    db.commit()
    return row


def vendor(db: Session, vendor_id) -> MfgSupplier:
    row = db.get(MfgSupplier, vendor_id) if vendor_id else None
    if row is None:
        raise PurchasingError("Pick a vendor", 404)
    return row


# ---------------------------------------------------------------- purchase orders


def order(db: Session, number: str, *, lock: bool = False) -> MfgPurchaseOrder:
    query = select(MfgPurchaseOrder).where(MfgPurchaseOrder.number == number)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise PurchasingError("Purchase order not found", 404)
    return row


def lines(db: Session, po: MfgPurchaseOrder) -> list[MfgPurchaseOrderLine]:
    """In the order they were added."""
    return list(db.scalars(select(MfgPurchaseOrderLine).where(MfgPurchaseOrderLine.purchase_order_id == po.id)
                           .order_by(MfgPurchaseOrderLine.position, MfgPurchaseOrderLine.id)).all())


def line_amount(line: MfgPurchaseOrderLine) -> Decimal:
    gross = Decimal(line.quantity) * Decimal(line.unit_price or 0)
    return (gross - Decimal(line.discount_amount or 0) + Decimal(line.tax_amount or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def price_text(value) -> str:
    """A unit price: cents, or up to 4 places when it has them ($4.255 a yard), so quantity times price adds up."""
    text = f"{Decimal(value):,.4f}"
    whole, places = text.split(".")
    return f"${whole}.{places.rstrip('0').ljust(2, '0')}"


def totals(po: MfgPurchaseOrder, rows: list[MfgPurchaseOrderLine]) -> dict[str, Decimal]:
    subtotal = sum((line_amount(r) for r in rows), ZERO)
    shipping, tax = Decimal(po.shipping_amount or 0), Decimal(po.tax_amount or 0)
    return {"subtotal": subtotal, "shipping": shipping, "tax": tax, "total": subtotal + shipping + tax}


def unpriced(rows: list[MfgPurchaseOrderLine]) -> int:
    return sum(1 for r in rows if r.unit_price is None)


def _draft(db: Session, number: str) -> MfgPurchaseOrder:
    po = order(db, number, lock=True)
    if PO_STATUS.get(po.status) != "Draft":
        raise PurchasingError(f"{po.number} is already {PO_STATUS[po.status].lower()}, so it can't be changed")
    return po


def create_order(db: Session, vendor_id, user_id) -> MfgPurchaseOrder:
    who = vendor(db, vendor_id)
    if not who.active:
        raise PurchasingError(f"{who.name} is turned off. Turn the vendor back on first")
    po = inventory.create_purchase_order(db, {"supplier_id": who.id, "payment_terms": who.payment_terms}, user_id)
    po.ship_to = SHIP_TO
    po.division = who.division
    db.commit()
    return po


def update_order(db: Session, number: str, data: dict) -> MfgPurchaseOrder:
    po = _draft(db, number)
    if data.get("payment_terms") not in terms.TERMS:
        raise PurchasingError("Payment terms are not on the list")
    po.payment_terms = data["payment_terms"]
    if data.get("division"):
        po.division = _division(data["division"])
    po.expected_on = data.get("expected_on")
    po.shipping_method = _text(data.get("shipping_method"), 120)
    po.supplier_reference = _text(data.get("supplier_reference"), 120)
    po.shipping_amount = cents(data.get("shipping_amount"), "Shipping")
    po.tax_amount = cents(data.get("tax_amount"), "Tax")
    po.ship_to = _text(data.get("ship_to")) or SHIP_TO
    po.notes = _text(data.get("notes"))
    db.commit()
    return po


def add_line(db: Session, number: str, data: dict) -> MfgPurchaseOrderLine:
    """A stock item, or anything else by description."""
    po = _draft(db, number)
    item = db.get(MfgInventoryItem, data["item_id"]) if data.get("item_id") else None
    description = _text(data.get("description"), 255) or (item.name if item else None)
    if not description:
        raise PurchasingError("Pick a stock item or type what you are ordering")
    qty = inventory._d(data.get("quantity"), "Quantity")
    if qty <= 0:
        raise PurchasingError("Quantity must be more than zero")
    price = inventory._money(data.get("unit_price"))
    if price is not None and price < 0:
        raise PurchasingError("Price can't be negative")
    if data.get("unit"):
        unit = inventory._unit(db, data["unit"])
    else:
        unit = db.get(MfgUnit, item.stock_unit_id) if item else inventory._unit(db, "ea")
    if item is not None:
        inventory.convert(db, item, qty, unit.code)  # refuses a unit this item can't be stocked in
    last = db.scalar(select(func.coalesce(func.max(MfgPurchaseOrderLine.position), 0)).where(MfgPurchaseOrderLine.purchase_order_id == po.id))
    row = MfgPurchaseOrderLine(
        purchase_order_id=po.id, item_id=item.id if item else None, description=description, quantity=qty, unit_id=unit.id, unit_price=price,
        discount_amount=Decimal(0), tax_amount=Decimal(0), supplier_part_number=_text(data.get("supplier_part_number"), 80), position=int(last) + 1,
    )
    db.add(row)
    db.commit()
    return row


def remove_line(db: Session, number: str, line_id) -> None:
    po = _draft(db, number)
    row = db.get(MfgPurchaseOrderLine, line_id)
    if row is None or row.purchase_order_id != po.id:
        raise PurchasingError("That line is already gone", 404)
    db.delete(row)
    db.commit()


def place(db: Session, number: str, user_id) -> MfgPurchaseOrder:
    """Approve a draft and mark it ordered. From here it can't be edited, and its stock items show as incoming."""
    po = _draft(db, number)
    if not lines(db, po):
        raise PurchasingError("Add at least one line first")
    po.order_date = terms.shop_date()
    po.ordered_at = datetime.now(timezone.utc)
    step = {"draft": "awaiting_approval", "awaiting_approval": "approved", "approved": "ordered"}
    while po.status != "ordered":
        po = inventory.set_po_status(db, po.id, step[po.status], user_id)
    return po


def cancel(db: Session, number: str, user_id) -> MfgPurchaseOrder:
    po = order(db, number)
    if db.scalar(select(func.count()).select_from(MfgVendorInvoice).where(MfgVendorInvoice.purchase_order_id == po.id, MfgVendorInvoice.status != "void")):
        raise PurchasingError("This purchase order has a vendor invoice on it. Void the invoice first")
    return inventory.set_po_status(db, po.id, "cancelled", user_id)


def close(db: Session, number: str, user_id) -> MfgPurchaseOrder:
    """Nothing more is coming (or everything came)."""
    return inventory.set_po_status(db, order(db, number).id, "closed", user_id)


def receiving_location(db: Session) -> MfgStorageLocation:
    """Where received stock goes when staff don't pick a place: the only location, or one called Shop."""
    found = list(db.scalars(select(MfgStorageLocation).order_by(MfgStorageLocation.code)).all())
    for row in found:
        if row.code == "SHOP":
            return row
    if len(found) == 1:
        return found[0]
    return inventory.create_location(db, {"code": "SHOP", "name": "Shop", "kind": "room"})


def receive(db: Session, number: str, quantities: dict[str, str], *, location_id=None, packing_slip: str | None = None, user_id=None) -> MfgPurchaseOrder:
    """Record what arrived. Stock items go into inventory; anything else is only ticked off."""
    po = order(db, number)
    if po.status not in OPEN_PO:
        raise PurchasingError("Only an ordered purchase order can be received")
    place_id = location_id or receiving_location(db).id
    po = order(db, number, lock=True)
    if po.status not in OPEN_PO:
        raise PurchasingError("Only an ordered purchase order can be received")
    stock, other = [], []
    for line in lines(db, po):
        raw = (quantities.get(str(line.id)) or "").strip()
        if not raw:
            continue
        qty = inventory._d(raw, "Quantity received")
        if qty == 0:
            continue
        left = Decimal(line.quantity) - Decimal(line.qty_received)
        if qty < 0 or qty > left:
            raise PurchasingError(f"{line.description}: enter up to {left:g}, the number still to come")
        (stock if line.item_id else other).append((line, qty))
    if not stock and not other:
        raise PurchasingError("Enter how many of something arrived")
    for line, qty in other:
        line.qty_received = Decimal(line.qty_received) + qty
    db.flush()
    if stock:  # also sets the order's status, from every line, and commits
        inventory.create_receipt(db, po.id, {
            "packing_slip": _text(packing_slip, 120),
            "lines": [{"purchase_order_line_id": line.id, "location_id": place_id, "accepted_qty": str(qty)} for line, qty in stock],
        }, user_id)
    else:
        done = all(Decimal(r.qty_received) >= Decimal(r.quantity) for r in lines(db, po))
        po.status = "received" if done else "partially_received"
        db.commit()
    return po


# ---------------------------------------------------------------- vendor invoices


def invoice(db: Session, number: str, *, lock: bool = False) -> MfgVendorInvoice:
    query = select(MfgVendorInvoice).where(MfgVendorInvoice.number == number)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise PurchasingError("Vendor invoice not found", 404)
    return row


def paid_by_invoice(db: Session, invoice_ids=None) -> dict:
    query = select(MfgVendorPayment.vendor_invoice_id, func.sum(MfgVendorPayment.amount)).where(MfgVendorPayment.voided_at.is_(None))
    if invoice_ids is not None:
        query = query.where(MfgVendorPayment.vendor_invoice_id.in_(list(invoice_ids)))
    return {k: Decimal(v) for k, v in db.execute(query.group_by(MfgVendorPayment.vendor_invoice_id)).all()}


def balance(row: MfgVendorInvoice, paid) -> Decimal:
    return ZERO if row.status == "void" else Decimal(row.total) - Decimal(paid or 0)


def invoice_state(row: MfgVendorInvoice, paid) -> str:
    """Void, Paid, Overdue, Partly Paid or Unpaid: the same words customer invoices use."""
    if row.status == "void":
        return "Void"
    if balance(row, paid) <= 0:
        return "Paid"
    if row.due_on < terms.shop_date():
        return "Overdue"
    return "Partly Paid" if Decimal(paid or 0) > 0 else "Unpaid"


def billed_on(db: Session, po: MfgPurchaseOrder) -> dict[str, Decimal]:
    """What the vendor has invoiced so far on a purchase order."""
    row = db.execute(
        select(func.coalesce(func.sum(MfgVendorInvoice.subtotal), 0), func.coalesce(func.sum(MfgVendorInvoice.shipping_amount), 0),
               func.coalesce(func.sum(MfgVendorInvoice.tax_amount), 0))
        .where(MfgVendorInvoice.purchase_order_id == po.id, MfgVendorInvoice.status != "void")
    ).one()
    subtotal, shipping, tax = (Decimal(v) for v in row)
    return {"subtotal": subtotal, "shipping": shipping, "tax": tax, "total": subtotal + shipping + tax}


def save_invoice(db: Session, number: str | None, data: dict, user_id) -> MfgVendorInvoice:
    """Enter a vendor's invoice (number None) or correct one that has no payment on it."""
    vendor_number = " ".join((data.get("vendor_number") or "").split())[:80]
    if not vendor_number:
        raise PurchasingError("Enter the invoice number from the vendor's invoice")
    day = data.get("invoice_date")
    if not isinstance(day, date):
        raise PurchasingError("Enter the date on the vendor's invoice")
    if day > terms.shop_date():
        raise PurchasingError("The invoice date can't be in the future")
    code = data.get("payment_terms")
    if code not in terms.TERMS:
        raise PurchasingError("Payment terms are not on the list")
    if data.get("category") not in CATEGORIES:
        raise PurchasingError("Pick what this was for")
    amounts = {k: cents(data.get(k), label) for k, label in (("subtotal", "Amount"), ("shipping_amount", "Shipping"), ("tax_amount", "Tax"))}
    total = sum(amounts.values(), ZERO)
    if total <= 0:
        raise PurchasingError("Enter the amount")
    if number is None:
        po = order(db, data["po"]) if data.get("po") else None
        if po is not None and po.status not in (*OPEN_PO, "received", "closed"):
            raise PurchasingError(f"{po.number} hasn't been ordered yet")
        who = vendor(db, po.supplier_id if po else data.get("supplier_id"))
        row = MfgVendorInvoice(number=next_number(db, MfgVendorInvoice.number, "VI"), supplier_id=who.id, purchase_order_id=po.id if po else None,
                               division=po.division if po else "forge", created_by=user_id)
    else:
        row = invoice(db, number, lock=True)
        who = vendor(db, row.supplier_id)
        if row.status == "void":
            raise PurchasingError("A void invoice can't be changed")
        if paid_by_invoice(db, [row.id]):
            raise PurchasingError("This invoice has a payment on it. Void the payment before changing the invoice", 409)
    if data.get("division"):
        row.division = _division(data["division"])
    row.vendor_number = vendor_number
    row.invoice_date = day
    row.payment_terms = code
    row.due_on = data.get("due_on") or terms.due_date(code, day)
    if row.due_on < day:
        raise PurchasingError("The due date is before the invoice date")
    row.category = data["category"]
    row.subtotal, row.shipping_amount, row.tax_amount, row.total = amounts["subtotal"], amounts["shipping_amount"], amounts["tax_amount"], total
    row.notes = _text(data.get("notes"))
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_mfg_vendor_invoice_number" in str(exc.orig):
            raise PurchasingError(f"Invoice {vendor_number} from {who.name} is already entered", 409) from exc
        raise PurchasingError("That didn't save. Try again", 409) from exc
    return row


def void_invoice(db: Session, number: str, reason: str | None) -> MfgVendorInvoice:
    row = invoice(db, number, lock=True)
    if row.status == "void":
        raise PurchasingError("That invoice is already void")
    if paid_by_invoice(db, [row.id]):
        raise PurchasingError("This invoice has a payment on it. Void the payment first", 409)
    reason = " ".join((reason or "").split())[:200]
    if not reason:
        raise PurchasingError("Say why the invoice is being voided")
    row.status = "void"
    row.void_reason = reason
    row.voided_at = datetime.now(timezone.utc)
    db.commit()
    return row


def pay_methods() -> dict[str, str]:
    """The customer payment methods, less store credit, which only we give."""
    from app.mfg.sales import METHOD_LABELS

    return {k: v for k, v in METHOD_LABELS.items() if k != "store_credit"}


def pay(db: Session, number: str, data: dict, user_id) -> MfgVendorPayment:
    """Record money already paid to the vendor. Nothing is charged or transferred."""
    from app.mfg.sales import _payment_details

    method = data.get("method")
    if method not in pay_methods():
        raise PurchasingError("Pick how it was paid")
    row = invoice(db, number, lock=True)
    if row.status == "void":
        raise PurchasingError("A void invoice can't be paid")
    owed = balance(row, paid_by_invoice(db, [row.id]).get(row.id))
    amount = cents(data.get("amount"))
    if amount <= 0:
        raise PurchasingError("Enter the amount paid")
    if amount > owed:
        raise PurchasingError(f"That is more than the ${owed:,.2f} still owed on this invoice")
    details = _payment_details(method, {**data, "need_check_number": True})
    posted = details.pop("posted_at", None)
    payment = MfgVendorPayment(vendor_invoice_id=row.id, method=method, amount=amount, external_reference=_text(data.get("external_reference"), 120),
                               recorded_by=user_id, **details)
    if posted is not None:
        payment.paid_at = posted
    db.add(payment)
    db.commit()
    return payment


def void_payment(db: Session, payment_id, reason: str | None) -> tuple[MfgVendorPayment, MfgVendorInvoice]:
    payment = db.get(MfgVendorPayment, payment_id, with_for_update=True)
    if payment is None:
        raise PurchasingError("Payment not found", 404)
    if payment.voided_at is not None:
        raise PurchasingError("That payment is already void")
    reason = " ".join((reason or "").split())[:200]
    if not reason:
        raise PurchasingError("Say why the payment is being voided")
    payment.voided_at = datetime.now(timezone.utc)
    payment.void_reason = reason
    db.commit()
    return payment, db.get(MfgVendorInvoice, payment.vendor_invoice_id)


# ---------------------------------------------------------------- the vendor's own paperwork (PDF or photo)


def _file_dir(row: MfgVendorInvoice) -> Path:
    from app.config import get_settings
    from app.mfg.storage import storage_root

    return storage_root(get_settings().mfg_storage_root) / "vendor-invoices" / str(row.id)


def files(row: MfgVendorInvoice) -> list[str]:
    folder = _file_dir(row)
    return sorted(p.name for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []


def file_path(row: MfgVendorInvoice, name: str) -> Path | None:
    return _file_dir(row) / name if name in files(row) else None


def check_file(filename: str, data: bytes) -> str:
    """Refuse a file before anything is saved. Returns the name to store it under."""
    from app.mfg.equipment_media import safe_name

    name = safe_name(filename)
    ext = Path(name).suffix.lower()
    if not data:
        raise PurchasingError("That file is empty")
    if len(data) > MAX_FILE:
        raise PurchasingError("Files must be under 25 MB")
    head = {".pdf": data[:1024].lstrip().startswith(b"%PDF"), ".png": data.startswith(b"\x89PNG"), ".webp": data[8:12] == b"WEBP"}
    if ext not in FILE_EXT or not head.get(ext, data.startswith(b"\xff\xd8")):
        raise PurchasingError("Attach a PDF or a photo (JPG, PNG, WebP)")
    return name


def add_file(row: MfgVendorInvoice, filename: str, data: bytes) -> str:
    name = check_file(filename, data)
    folder = _file_dir(row)
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < 200 * 1024 * 1024:
        raise PurchasingError("The server is nearly full, so the file wasn't saved")
    target, n = folder / name, 1
    while target.exists():
        n += 1
        target = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
    target.write_bytes(data)
    return target.name
